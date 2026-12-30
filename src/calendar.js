const renderCalendar = (function () {
  const reset = document.getElementById('owcal-reset');
  var trigger = document.getElementById('owcal-trigger');
  var triggerDate = document.getElementById('owcal-trigger-date');
  var triggerBadge = document.getElementById('owcal-trigger-badge');
  var dialog = document.getElementById('owcal-dialog');
  var titleEl = document.getElementById('owcal-title');
  var prevBtn = document.getElementById('owcal-prev');
  var nextBtn = document.getElementById('owcal-next');
  var statusEl = document.getElementById('owcal-status');
  var gridEl = document.getElementById('owcal-grid');
  var latestBtn = document.getElementById('owcal-latest');

  const latestDate = DATA.dates.at(-1);
  const availableSet = new Set(DATA.dates);
  const locked = DATA.dates.length === 1;
  const state = {selected:latestDate, viewY:0, viewM:0};
  function parseISO(iso) {
    const [y,m] = iso.split('-').map(Number);
    return {y,m};
  }
  function toISO(y,m,d) {
    return [y, String(m).padStart(2,'0'), String(d).padStart(2,'0')].join('-');
  }
  function monthKey(iso) {
    const {y,m} = parseISO(iso);
    return y*12+m-1;
  }
  const minMonthKey = monthKey(DATA.dates[0]);
  const maxMonthKey = monthKey(latestDate);
  reset.onclick = () => selectDate(latestDate);

  function renderTrigger() {
    var selected = state.selected;
    var isLatest = !!selected && selected === latestDate;
    triggerDate.textContent = selected || '—';
    triggerBadge.hidden = false;
    reset.hidden = isLatest;
    triggerBadge.textContent = isLatest ? '最新' : '历史';
    triggerBadge.className = 'owcal-badge' + (isLatest ? ' is-latest' : ' is-history');

    trigger.disabled = locked;
    trigger.setAttribute('aria-disabled', locked ? 'true' : 'false');
    trigger.setAttribute('aria-expanded', dialog.open ? 'true' : 'false');

    var statusText = selected ? (isLatest ? '最新数据' : '历史数据') : '';
    if (!selected) {
      trigger.setAttribute('aria-label', '选择数据日期，暂无可用日期');
      trigger.title = '暂无可用日期';
    } else if (locked) {
      trigger.setAttribute('aria-label', '数据日期 ' + selected + '，' + statusText + '，离线单日快照不可切换');
      trigger.title = selected + ' · ' + statusText + '（离线单日快照，无其他日期可选）';
    } else {
      trigger.setAttribute('aria-label', '数据日期 ' + selected + '，' + statusText + '，点击选择其他日期');
      trigger.title = '数据日期 ' + selected + ' · ' + statusText + '，点击切换日期';
    }
    const days = Math.floor((Date.now() - Date.parse(latestDate)) / 86400000);
    if (isLatest && days >= 3) {
      trigger.dataset.stale = days >= 7 ? 'week' : 'days';
      trigger.title += `，距今 ${days} 天`;
      trigger.setAttribute('aria-label', trigger.title);
    } else {
      delete trigger.dataset.stale;
    }
  }

  function renderStatus() {
    var selected = state.selected;
    if (!selected) {
      statusEl.innerHTML = '<span class="owcal-status-text">暂无可用日期</span>';
      return;
    }
    var isLatest = selected === latestDate;
    statusEl.innerHTML =
      '<span class="owcal-pill' + (isLatest ? '' : ' is-history') + '">' + (isLatest ? '最新' : '历史') + '</span>' +
      '<span class="owcal-status-text">' +
        (isLatest
          ? '当前为最新数据 · ' + esc(selected)
          : '当前 ' + esc(selected) + ' · 最新 ' + esc(latestDate)) +
      '</span>';
  }

  function renderReturnButton() {
    var show = !!state.selected && !!latestDate && state.selected !== latestDate;
    latestBtn.hidden = !show;
    if (show) {
      latestBtn.textContent = '返回最新（' + latestDate + '）';
      latestBtn.setAttribute('aria-label', '返回最新数据 ' + latestDate);
      latestBtn.title = '返回最新数据 ' + latestDate;
    }
  }

  function renderGrid() {
    if (!state.viewY || !state.viewM) return;
    titleEl.textContent = state.viewY + '年' + state.viewM + '月';

    var key = state.viewY * 12 + (state.viewM - 1);
    prevBtn.disabled = minMonthKey === null || key <= minMonthKey;
    nextBtn.disabled = maxMonthKey === null || key >= maxMonthKey;

    // Monday-first week grid, matching the weekday header.
    var firstDow = new Date(Date.UTC(state.viewY, state.viewM - 1, 1)).getUTCDay();
    var offset = (firstDow + 6) % 7;
    var daysInMonth = new Date(Date.UTC(state.viewY, state.viewM, 0)).getUTCDate();
    var html = '';
    var i;
    for (i = 0; i < offset; i++) {
      html += '<span class="owcal-day is-blank" aria-hidden="true"></span>';
    }
    for (var day = 1; day <= daysInMonth; day++) {
      var iso = toISO(state.viewY, state.viewM, day);
      if (availableSet.has(iso) && (navigator.onLine || cachedDates.has(iso))) {
        var isSelected = iso === state.selected;
        var isLatest = iso === latestDate;
        var cls = 'owcal-day is-available' +
          (isSelected ? ' is-selected' : '') +
          (isLatest ? ' is-latest' : '');
        var desc = iso + (isLatest ? '，最新数据' : '，历史数据');
        html += '<button type="button" class="' + cls + '" data-owcal-date="' + iso + '"' +
          ' aria-pressed="' + (isSelected ? 'true' : 'false') + '"' +
          ' aria-label="' + desc + '" title="' + desc + '">' +
          '<span class="owcal-day-num">' + day + '</span>' +
          (isLatest ? '<span class="owcal-day-tag">最新</span>' : '') +
        '</button>';
      } else {
        html += '<button type="button" class="owcal-day is-unavailable" disabled aria-disabled="true" tabindex="-1"' +
          ' aria-label="' + iso + (availableSet.has(iso) ? '，离线未缓存' : '，无数据') + '">' + day + '</button>';
      }
    }
    gridEl.innerHTML = html;
  }

  function positionDialog() {
    var rect = trigger.getBoundingClientRect();
    var gap = 8;
    var pad = 10;
    var vw = document.documentElement.clientWidth || window.innerWidth;
    var vh = window.innerHeight;
    var width = Math.min(324, vw - pad * 2);
    dialog.style.width = width + 'px';

    var height = dialog.offsetHeight;
    var left = rect.right - width;
    if (left < pad) left = pad;
    if (left + width > vw - pad) left = Math.max(pad, vw - pad - width);

    var top = rect.bottom + gap;
    if (top + height > vh - pad) {
      var above = rect.top - gap - height;
      top = above >= pad ? above : Math.max(pad, vh - pad - height);
    }
    dialog.style.left = Math.round(left) + 'px';
    dialog.style.top = Math.round(top) + 'px';
  }

  function renderCalendar(date = state.selected) {
    state.selected = date;
    renderTrigger();
    if (dialog.open) {
      const focused = document.activeElement.dataset.owcalDate;
      renderStatus();
      renderReturnButton();
      renderGrid();
      if (focused) (gridEl.querySelector(`[data-owcal-date="${focused}"]`) || dialog.querySelector('button:enabled'))?.focus();
    }
  }

  function openDialog() {
    if (locked || dialog.open) return;
    var parts = parseISO(state.selected || latestDate);
    if (parts) {
      state.viewY = parts.y;
      state.viewM = parts.m;
    }
    renderStatus();
    renderReturnButton();
    renderGrid();
    trigger.setAttribute('aria-expanded', 'true');

    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');

    positionDialog();
    var selectedCell = gridEl.querySelector('.owcal-day.is-selected');
    if (selectedCell) selectedCell.focus({ preventScroll: true });
  }

  function shiftMonth(delta) {
    var target = state.viewY * 12 + (state.viewM - 1) + delta;
    if (minMonthKey !== null && target < minMonthKey) return;
    if (maxMonthKey !== null && target > maxMonthKey) return;
    state.viewY = Math.floor(target / 12);
    state.viewM = (target % 12) + 1;
    renderGrid();
  }

  function chooseDate(iso) {
    dialog.close();
    selectDate(iso);
  }

  trigger.addEventListener('click', function () {
    if (locked) return;
    if (dialog.open) dialog.close();
    else openDialog();
  });

  dialog.addEventListener('close', function () {
    trigger.setAttribute('aria-expanded', 'false');
  });

  dialog.addEventListener('click', function (event) {
    if (event.target !== dialog) return;
    var rect = dialog.getBoundingClientRect();
    var outside = event.clientX < rect.left || event.clientX > rect.right ||
      event.clientY < rect.top || event.clientY > rect.bottom;
    if (outside) dialog.close();
  });

  prevBtn.addEventListener('click', function () { shiftMonth(-1); });
  nextBtn.addEventListener('click', function () { shiftMonth(1); });

  gridEl.addEventListener('click', function (event) {
    var btn = event.target.closest ? event.target.closest('button[data-owcal-date]') : null;
    if (!btn || btn.disabled) return;
    var iso = btn.getAttribute('data-owcal-date');
    if (!availableSet.has(iso)) return;
    chooseDate(iso);
  });

  latestBtn.addEventListener('click', function () {
    if (latestDate) chooseDate(latestDate);
  });

  window.addEventListener('resize', function () {
    if (dialog.open) positionDialog();
  });
  window.addEventListener('scroll', function () {
    if (dialog.open) positionDialog();
  }, true);

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) renderTrigger();
  });
  return renderCalendar;
})();
