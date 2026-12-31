const renderCalendar = (function () {
  var reset = document.getElementById('owcal-reset');
  var trigger = document.getElementById('owcal-trigger');
  var triggerDate = document.getElementById('owcal-trigger-date');
  var triggerBadge = document.getElementById('owcal-trigger-badge');
  var dialog = document.getElementById('owcal-dialog');
  var titleEl = document.getElementById('owcal-title');
  var prevBtn = document.getElementById('owcal-prev');
  var nextBtn = document.getElementById('owcal-next');
  var closeBtn = document.getElementById('owcal-close');
  var statusBox = document.getElementById('owcal-status');
  var statusMain = document.getElementById('owcal-status-main');
  var retryBtn = document.getElementById('owcal-retry');
  var gridEl = document.getElementById('owcal-grid');
  var hintEl = document.getElementById('owcal-hint');
  var latestBtn = document.getElementById('owcal-latest');

  var dates = Array.isArray(DATA.dates) ? DATA.dates.slice() : [];
  var latestDate = dates.length ? dates[dates.length - 1] : null;
  var availableSet = new Set(dates);
  var locked = dates.length <= 1;
  var state = {selected: latestDate, viewY: 0, viewM: 0, roving: null, pending: null, error: null};
  var modalOpen = false;

  function parseISO(iso) {
    if (typeof iso !== 'string') return null;
    var match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
    if (!match) return null;
    return {y: Number(match[1]), m: Number(match[2]), d: Number(match[3])};
  }
  function toISO(y, m, d) {
    return [y, String(m).padStart(2, '0'), String(d).padStart(2, '0')].join('-');
  }
  function monthKey(iso) {
    var parts = parseISO(iso);
    return parts ? parts.y * 12 + parts.m - 1 : null;
  }
  function dayNumber(iso) {
    var parts = parseISO(iso);
    return parts ? Date.UTC(parts.y, parts.m - 1, parts.d) / 86400000 : NaN;
  }
  function addDays(iso, delta) {
    var parts = parseISO(iso);
    if (!parts) return null;
    var date = new Date(Date.UTC(parts.y, parts.m - 1, parts.d + delta));
    return toISO(date.getUTCFullYear(), date.getUTCMonth() + 1, date.getUTCDate());
  }
  function sameDayInMonth(iso, y, m) {
    var parts = parseISO(iso);
    var last = new Date(Date.UTC(y, m, 0)).getUTCDate();
    return toISO(y, m, Math.min(parts ? parts.d : 1, last));
  }

  var minMonthKey = monthKey(dates[0]);
  var maxMonthKey = monthKey(latestDate);

  function isOffline() {
    return typeof hosted !== 'undefined' && !!hosted && !navigator.onLine;
  }
  function isCached(iso) {
    return typeof cachedDates !== 'undefined' && cachedDates.has(iso);
  }
  function isSelectable(iso) {
    if (!availableSet.has(iso)) return false;
    // The snapshot already in memory remains available if connectivity drops.
    return iso === state.selected || navigator.onLine || isCached(iso);
  }

  function renderTrigger() {
    var selected = state.selected;
    var isLatest = !!selected && selected === latestDate;
    var pending = state.pending;
    var error = state.error;
    var offline = isOffline();

    triggerDate.textContent = selected || '—';
    triggerBadge.hidden = false;
    reset.hidden = !selected || isLatest || locked;

    if (pending) {
      triggerBadge.textContent = '加载中';
      triggerBadge.className = 'owcal-badge is-loading';
    } else if (error) {
      triggerBadge.textContent = '失败';
      triggerBadge.className = 'owcal-badge is-error';
    } else if (isLatest) {
      triggerBadge.textContent = '最新';
      triggerBadge.className = 'owcal-badge is-latest';
    } else {
      triggerBadge.textContent = '历史';
      triggerBadge.className = 'owcal-badge is-history';
    }

    trigger.disabled = locked || !latestDate;
    trigger.setAttribute('aria-disabled', trigger.disabled ? 'true' : 'false');
    trigger.setAttribute('aria-expanded', dialog.open ? 'true' : 'false');
    trigger.setAttribute('aria-busy', pending ? 'true' : 'false');

    var statusText = selected ? (isLatest ? '最新数据' : '历史数据') : '';
    var title;
    if (!selected) {
      title = '暂无可用日期';
    } else if (pending) {
      title = selected + ' · 正在加载 ' + pending + ' 数据';
    } else if (error) {
      title = selected + ' · ' + statusText + ' · ' + error.date + ' 加载失败';
    } else if (locked) {
      title = selected + ' · ' + statusText + '（离线单日快照，无其他日期可选）';
    } else {
      title = '数据日期 ' + selected + ' · ' + statusText + '，点击切换日期';
    }

    var days = latestDate ? Math.floor((Date.now() - Date.parse(latestDate)) / 86400000) : 0;
    if (isLatest && latestDate && Number.isFinite(days) && days >= 3) {
      trigger.dataset.stale = days >= 7 ? 'week' : 'days';
      title += '，距今 ' + days + ' 天';
    } else {
      delete trigger.dataset.stale;
    }
    if (offline) title += '，当前离线';

    trigger.title = title;
    trigger.setAttribute('aria-label', selected ? title : '选择数据日期，暂无可用日期');
  }

  function renderHint() {
    if (!hintEl) return;
    hintEl.textContent = isOffline() ? '离线：仅可选已缓存日期' : '仅可选有数据的日期';
  }

  function renderStatus() {
    renderHint();
    if (!statusMain) return;
    statusBox.classList.remove('is-error', 'is-loading');
    retryBtn.hidden = true;

    if (state.pending) {
      statusBox.classList.add('is-loading');
      statusMain.innerHTML =
        '<span class="owcal-pill is-loading">加载中</span>' +
        '<span class="owcal-status-text">正在加载 ' + esc(state.pending) + ' 数据…</span>';
      return;
    }
    if (state.error) {
      statusBox.classList.add('is-error');
      retryBtn.hidden = !state.error.date || !availableSet.has(state.error.date);
      statusMain.innerHTML =
        '<span class="owcal-pill is-error">失败</span>' +
        '<span class="owcal-status-text">' + esc(state.error.date) + ' 数据加载失败' +
          (state.error.message ? '：' + esc(state.error.message) : '') + '</span>';
      return;
    }

    var selected = state.selected;
    if (!selected) {
      statusMain.innerHTML = '<span class="owcal-status-text">暂无可用日期</span>';
      return;
    }
    var isLatest = selected === latestDate;
    var text = isLatest
      ? '当前为最新数据 · ' + esc(selected)
      : '当前 ' + esc(selected) + ' · 最新 ' + esc(latestDate);
    if (isOffline()) text += ' · 离线';
    statusMain.innerHTML =
      '<span class="owcal-pill' + (isLatest ? '' : ' is-history') + '">' + (isLatest ? '最新' : '历史') + '</span>' +
      '<span class="owcal-status-text">' + text + '</span>';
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
    titleEl.innerHTML = '<span class="owcal-sr-only">选择日期：</span>' + state.viewY + '年' + state.viewM + '月';

    var key = state.viewY * 12 + (state.viewM - 1);
    prevBtn.disabled = minMonthKey === null || key <= minMonthKey;
    nextBtn.disabled = maxMonthKey === null || key >= maxMonthKey;

    // Monday-first week grid, matching the weekday header.
    var firstDow = new Date(Date.UTC(state.viewY, state.viewM - 1, 1)).getUTCDay();
    var offset = (firstDow + 6) % 7;
    var daysInMonth = new Date(Date.UTC(state.viewY, state.viewM, 0)).getUTCDate();
    var selectedParts = parseISO(state.selected);
    var selectedInView = !!selectedParts && selectedParts.y === state.viewY && selectedParts.m === state.viewM;
    var days = [];
    var selectable = new Set();
    var day;
    for (day = 1; day <= daysInMonth; day++) {
      var iso = toISO(state.viewY, state.viewM, day);
      var available = availableSet.has(iso);
      var selectableDay = available && isSelectable(iso);
      if (selectableDay) selectable.add(iso);
      days.push({day: day, iso: iso, available: available, selectable: selectableDay});
    }

    var roving = state.roving && selectable.has(state.roving) ? state.roving : null;
    if (!roving && selectedInView && selectable.has(state.selected)) roving = state.selected;
    if (!roving && selectable.size) roving = days.find(function (item) { return item.selectable; }).iso;
    state.roving = roving;

    var html = '';
    for (var i = 0; i < offset; i++) {
      html += '<span class="owcal-day is-blank" aria-hidden="true"></span>';
    }
    for (var j = 0; j < days.length; j++) {
      var item = days[j];
      if (item.selectable) {
        var isSelected = item.iso === state.selected;
        var isLatest = item.iso === latestDate;
        var cls = 'owcal-day is-available' +
          (isSelected ? ' is-selected' : '') +
          (isLatest ? ' is-latest' : '');
        var desc = item.iso + (isLatest ? '，最新数据' : '，历史数据');
        html += '<button type="button" class="' + cls + '" data-owcal-date="' + item.iso + '"' +
          ' tabindex="' + (item.iso === roving ? '0' : '-1') + '"' +
          ' aria-pressed="' + (isSelected ? 'true' : 'false') + '"' +
          (isSelected ? ' aria-current="date"' : '') +
          ' aria-label="' + desc + '" title="' + desc + '">' +
          '<span class="owcal-day-num">' + item.day + '</span>' +
          (isLatest ? '<span class="owcal-day-tag">最新</span>' : '') +
        '</button>';
      } else {
        var why = item.available ? '离线未缓存' : '无数据';
        html += '<button type="button" class="owcal-day is-unavailable" disabled aria-disabled="true" tabindex="-1"' +
          ' aria-label="' + item.iso + '，' + why + '">' + item.day + '</button>';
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

  function focusDate(iso) {
    if (!iso) return false;
    var el = gridEl.querySelector('button[data-owcal-date="' + iso + '"]');
    if (!el || el.disabled) return false;
    state.roving = iso;
    el.focus({preventScroll: true});
    return true;
  }
  function focusRoving() {
    return focusDate(state.roving);
  }
  function focusFirstAvailable() {
    var first = gridEl.querySelector('button[data-owcal-date]:not(:disabled)');
    if (!first) return false;
    return focusDate(first.getAttribute('data-owcal-date'));
  }
  function focusLastAvailable() {
    var buttons = gridEl.querySelectorAll('button[data-owcal-date]:not(:disabled)');
    if (!buttons.length) return false;
    return focusDate(buttons[buttons.length - 1].getAttribute('data-owcal-date'));
  }
  function focusSibling(iso, direction) {
    var buttons = gridEl.querySelectorAll('button[data-owcal-date]:not(:disabled)');
    var current = -1;
    for (var i = 0; i < buttons.length; i++) {
      if (buttons[i].getAttribute('data-owcal-date') === iso) { current = i; break; }
    }
    var next = buttons[current + direction];
    if (!next) return false;
    return focusDate(next.getAttribute('data-owcal-date'));
  }
  function focusOffset(iso, delta) {
    var target = addDays(iso, delta);
    if (target && focusDate(target)) return true;
    var targetValue = dayNumber(target);
    if (!Number.isFinite(targetValue)) return false;
    var buttons = gridEl.querySelectorAll('button[data-owcal-date]:not(:disabled)');
    var best = null;
    var bestDiff = Infinity;
    for (var i = 0; i < buttons.length; i++) {
      var value = dayNumber(buttons[i].getAttribute('data-owcal-date'));
      var diff = delta > 0 ? value - targetValue : targetValue - value;
      if (diff >= 0 && diff < bestDiff) { best = buttons[i]; bestDiff = diff; }
    }
    if (!best) return false;
    return focusDate(best.getAttribute('data-owcal-date'));
  }

  function renderCalendar(date) {
    var hasDate = arguments.length > 0;
    if (hasDate) {
      if (date) state.selected = date;
      state.pending = null;
      state.error = null;
    }
    renderTrigger();
    if (dialog.open) {
      var focusedEl = document.activeElement;
      var focused = focusedEl && focusedEl.dataset ? focusedEl.dataset.owcalDate : null;
      var hadFocus = !!(focusedEl && dialog.contains(focusedEl));
      renderStatus();
      renderReturnButton();
      renderGrid();
      positionDialog();
      if (focused) {
        if (!focusDate(focused)) focusRoving();
      } else if (hadFocus && !dialog.contains(document.activeElement)) {
        if (!focusRoving()) focusFirstAvailable();
      }
    }
    return state.selected;
  }

  function refresh() {
    var active = document.activeElement;
    var hadFocus = !!(active && dialog.contains(active));
    renderTrigger();
    if (dialog.open) {
      renderStatus();
      renderReturnButton();
      positionDialog();
      if (hadFocus && !dialog.contains(document.activeElement)) {
        if (!focusRoving()) focusFirstAvailable();
      }
    }
  }

  function openDialog() {
    if (locked || !latestDate || dialog.open) return;
    var parts = parseISO(state.selected || latestDate);
    if (!parts) return;
    state.viewY = parts.y;
    state.viewM = parts.m;
    state.roving = state.selected || latestDate;
    renderStatus();
    renderReturnButton();
    renderGrid();
    trigger.setAttribute('aria-expanded', 'true');

    if (typeof dialog.showModal === 'function') {
      modalOpen = true;
      dialog.showModal();
      dialog.setAttribute('aria-modal', 'true');
    } else {
      modalOpen = false;
      dialog.setAttribute('open', '');
    }
    positionDialog();
    if (!focusRoving() && !focusFirstAvailable()) {
      dialog.focus({preventScroll: true});
    }
  }

  function shiftMonth(delta) {
    var target = state.viewY * 12 + (state.viewM - 1) + delta;
    if (minMonthKey !== null && target < minMonthKey) return;
    if (maxMonthKey !== null && target > maxMonthKey) return;
    state.viewY = Math.floor(target / 12);
    state.viewM = (target % 12) + 1;
    state.roving = null;
    renderGrid();
    if (dialog.open) positionDialog();
  }

  function shiftMonthFromGrid(iso, delta) {
    var target = state.viewY * 12 + (state.viewM - 1) + delta;
    if (minMonthKey !== null && target < minMonthKey) return;
    if (maxMonthKey !== null && target > maxMonthKey) return;
    var y = Math.floor(target / 12);
    var m = (target % 12) + 1;
    state.viewY = y;
    state.viewM = m;
    state.roving = sameDayInMonth(iso, y, m);
    renderGrid();
    if (dialog.open) positionDialog();
    if (!focusRoving() && !focusFirstAvailable()) dialog.focus({preventScroll: true});
  }

  function chooseDate(iso) {
    if (!iso) return;
    if (dialog.open) dialog.close();
    trigger.focus({preventScroll: true});
    if (typeof selectDate === 'function') selectDate(iso);
  }

  function handleGridKeydown(event) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    var btn = event.target && event.target.closest ? event.target.closest('button[data-owcal-date]') : null;
    if (!btn || btn.disabled) return;
    var iso = btn.getAttribute('data-owcal-date');
    var handled = true;
    if (event.key === 'ArrowLeft') focusSibling(iso, -1);
    else if (event.key === 'ArrowRight') focusSibling(iso, 1);
    else if (event.key === 'ArrowUp') focusOffset(iso, -7);
    else if (event.key === 'ArrowDown') focusOffset(iso, 7);
    else if (event.key === 'Home') focusFirstAvailable();
    else if (event.key === 'End') focusLastAvailable();
    else if (event.key === 'PageUp') shiftMonthFromGrid(iso, -1);
    else if (event.key === 'PageDown') shiftMonthFromGrid(iso, 1);
    else handled = false;
    if (handled) event.preventDefault();
  }

  reset.onclick = function () {
    if (latestDate && typeof selectDate === 'function') selectDate(latestDate);
  };

  trigger.addEventListener('click', function () {
    if (locked || !latestDate) return;
    if (dialog.open) dialog.close();
    else openDialog();
  });

  dialog.addEventListener('close', function () {
    modalOpen = false;
    dialog.removeAttribute('aria-modal');
    trigger.setAttribute('aria-expanded', 'false');
    if (!dialog.open && (document.activeElement === document.body || dialog.contains(document.activeElement))) {
      trigger.focus({preventScroll: true});
    }
  });

  dialog.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !modalOpen) {
      event.preventDefault();
      dialog.close();
    }
  });

  dialog.addEventListener('click', function (event) {
    if (event.target !== dialog) return;
    var rect = dialog.getBoundingClientRect();
    var outside = event.clientX < rect.left || event.clientX > rect.right ||
      event.clientY < rect.top || event.clientY > rect.bottom;
    if (outside) dialog.close();
  });

  closeBtn.addEventListener('click', function () { dialog.close(); });
  prevBtn.addEventListener('click', function () { shiftMonth(-1); });
  nextBtn.addEventListener('click', function () { shiftMonth(1); });

  gridEl.addEventListener('click', function (event) {
    var btn = event.target.closest ? event.target.closest('button[data-owcal-date]') : null;
    if (!btn || btn.disabled) return;
    var iso = btn.getAttribute('data-owcal-date');
    if (!isSelectable(iso)) return;
    chooseDate(iso);
  });
  gridEl.addEventListener('keydown', handleGridKeydown);
  gridEl.addEventListener('focusin', function (event) {
    var btn = event.target.closest ? event.target.closest('button[data-owcal-date]') : null;
    if (btn) state.roving = btn.getAttribute('data-owcal-date');
  });

  latestBtn.addEventListener('click', function () {
    if (latestDate) chooseDate(latestDate);
  });

  retryBtn.addEventListener('click', function () {
    var date = state.error && state.error.date;
    if (date) chooseDate(date);
  });

  window.addEventListener('resize', function () {
    if (dialog.open) positionDialog();
  });
  window.addEventListener('scroll', function () {
    if (dialog.open) positionDialog();
  }, true);

  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) renderTrigger();
  });

  // Snapshot-loading hooks for the page controller. Calling renderCalendar(date)
  // clears pending/error, so successful loads settle automatically.
  renderCalendar.setLoading = function (date) {
    state.pending = date || state.selected;
    state.error = null;
    refresh();
  };
  renderCalendar.setError = function (date, message) {
    state.pending = null;
    state.error = {date: date || state.selected, message: message || ''};
    refresh();
  };

  return renderCalendar;
})();
