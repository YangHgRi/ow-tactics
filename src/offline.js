  const siteRoot = new URL('./', location.href);
  const hosted = /^https?:$/.test(location.protocol) && !!document.querySelector('link[rel=manifest]');
  const cachedDates = new Set([DATA.snapshot.date]);
  const offlineIcon = document.getElementById('offline');
  const archiveUrl = date => new URL(`data/${date.slice(0,4)}/${date.slice(5,7)}/${date}.json`, siteRoot).href;
  let archives;

  function updateConnection() {
    offlineIcon.hidden = !hosted || navigator.onLine;
    renderCalendar();
  }

  async function enableOffline() {
    if (!hosted) return;
    window.addEventListener('online', updateConnection);
    window.addEventListener('offline', updateConnection);
    updateConnection();
    if (!isSecureContext || !('serviceWorker' in navigator)) return;
    navigator.serviceWorker.register('sw.js', {updateViaCache:'none'})
      .catch(error => console.warn('无法启用离线启动', error));
    try {
      archives = await caches.open(`ow-archives:${siteRoot.href}`);
      for (const request of await archives.keys()) {
        cachedDates.add(request.url.slice(-15,-5));
      }
      if (!navigator.onLine) updateConnection();
    } catch (error) {
      console.warn('无法读取离线日期', error);
    }
  }

  async function getArchive(date, signal) {
    const url = archiveUrl(date);
    let response;
    try {
      response = await fetch(url, {signal,cache:'no-cache'});
      if (!response.ok) throw Error(response.status);
    } catch (error) {
      if (signal.aborted || !archives) throw error;
      const saved = await archives.match(url);
      if (!saved) throw error;
      return saved.json();
    }
    const snapshot = await (archives ? response.clone() : response).json();
    if (snapshot.date !== date || !Number.isFinite(Date.parse(snapshot.collected_at)) ||
        !Array.isArray(snapshot.heroes) || !Array.isArray(snapshot.matchups)) throw Error('Invalid archive');
    if (archives && !signal.aborted) {
      try {
        await archives.put(url, response);
        cachedDates.add(date);
      } catch (error) {
        console.warn('无法缓存历史数据', error);
      }
    }
    return snapshot;
  }
