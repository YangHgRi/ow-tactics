  const siteRoot = new URL('./', location.href);
  const hosted = /^https?:$/.test(location.protocol) && !!document.querySelector('link[rel=manifest]');
  const cachedDates = new Set([DATA.snapshot.date]);
  const knownDates = new Set(Array.isArray(DATA.dates) ? DATA.dates : []);
  const offlineIcon = document.getElementById('offline');
  const archiveUrl = date => new URL(`data/${date.slice(0,4)}/${date.slice(5,7)}/${date}.json`, siteRoot).href;
  const archiveDatePattern = /\/(\d{4}-\d{2}-\d{2})\.json(?:$|\?)/;
  let archives = null;

  function updateConnection() {
    if (offlineIcon) offlineIcon.hidden = !hosted || navigator.onLine;
    renderCalendar();
  }

  function validateSnapshot(snapshot, date) {
    if (!snapshot || snapshot.date !== date || !Number.isFinite(Date.parse(snapshot.collected_at)) ||
        !Array.isArray(snapshot.heroes) || !Array.isArray(snapshot.matchups)) {
      throw Error('Invalid archive');
    }
    return snapshot;
  }

  function abortedError() {
    const error = new Error('Aborted');
    error.name = 'AbortError';
    return error;
  }

  async function readCached(url, date, signal) {
    if (!archives) return null;
    if (signal && signal.aborted) throw abortedError();
    let saved;
    try {
      saved = await archives.match(url);
    } catch (error) {
      console.warn('无法读取离线历史数据', error);
      return null;
    }
    if (!saved) return null;
    try {
      return validateSnapshot(await saved.json(), date);
    } catch (error) {
      console.warn('离线历史数据无效', error);
      return null;
    }
  }

  async function enableOffline() {
    if (!hosted) return;
    window.addEventListener('online', updateConnection);
    window.addEventListener('offline', updateConnection);
    window.addEventListener('pageshow', updateConnection);
    updateConnection();
    if (isSecureContext && 'serviceWorker' in navigator) {
      navigator.serviceWorker.register('sw.js', {updateViaCache:'none'})
        .catch(error => console.warn('无法启用离线启动', error));
    }
    try {
      archives = await caches.open(`ow-archives:${siteRoot.href}`);
      for (const request of await archives.keys()) {
        const match = archiveDatePattern.exec(new URL(request.url).pathname);
        if (match && (!knownDates.size || knownDates.has(match[1]))) cachedDates.add(match[1]);
      }
    } catch (error) {
      console.warn('无法读取离线日期', error);
    }
    updateConnection();
  }

  async function getArchive(date, signal) {
    const url = archiveUrl(date);
    if (signal && signal.aborted) throw abortedError();
    // When the browser already knows it is offline, avoid waiting on a doomed request.
    if (!navigator.onLine) {
      const cached = await readCached(url, date, signal);
      if (cached) {
        cachedDates.add(date);
        return cached;
      }
    }

    let response;
    try {
      response = await fetch(url, {signal,cache:'no-cache'});
      if (!response.ok) throw Error('HTTP ' + response.status);
    } catch (error) {
      if (signal && signal.aborted) throw error;
      const cached = await readCached(url, date, signal);
      if (cached) {
        cachedDates.add(date);
        return cached;
      }
      throw error;
    }

    let cachedCopy = null;
    if (archives) {
      try {
        cachedCopy = response.clone();
      } catch (error) {
        console.warn('无法准备历史数据缓存', error);
      }
    }
    let snapshot;
    try {
      snapshot = validateSnapshot(await response.json(), date);
    } catch (error) {
      const cached = await readCached(url, date, signal);
      if (cached) {
        cachedDates.add(date);
        return cached;
      }
      throw error;
    }
    if (cachedCopy && !(signal && signal.aborted)) {
      try {
        await archives.put(url, cachedCopy);
        cachedDates.add(date);
      } catch (error) {
        console.warn('无法缓存历史数据', error);
      }
    }
    return snapshot;
  }
