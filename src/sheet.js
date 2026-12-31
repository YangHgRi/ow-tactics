  var sheetEl = document.getElementById('sheet');
  var sheetSurface = document.getElementById('sheet-surface');
  var sheetGrab = document.getElementById('sheet-grab');
  var sheetHead = document.getElementById('sheet-head');
  var sheetTitle = document.getElementById('sheet-title');
  var sheetBody = document.getElementById('sheet-body');
  const sheetRoster = document.querySelector('.roster-panel');
  const sheetSignals = {
    '单挑': '在双方直接击杀交换中占优',
    '团战': '在双方同时参与的团战中占优',
    '混合': '在单挑和团战中均占优'
  };
  const confidenceNames = { L:'有限', G:'良好', H:'高', VH:'极高' };
  const sheetMobile = window.matchMedia('(max-width:820px)');
  let sheetDrag = null;
  let rosterScroll = null;
  let sheetKind = null;
  let sheetMode = 'sheet';
  let sheetTrigger = null;
  let pointerStartedInside = false;

  function clamp(value, min, max) {
    return Math.min(Math.max(value, min), Math.max(min, max));
  }

  function collectedTime() {
    return new Date(META.collected_at).toLocaleString('sv-SE', {
      timeZone:'Asia/Shanghai', dateStyle:'short', timeStyle:'medium'
    });
  }

  function sheetInfoHtml() {
    const collected = esc(collectedTime().slice(0, 16));
    return `<div class="sheet-stats">
      <dl class="sheet-facts">
        <div><dt>采集时间</dt><dd>${collected}（北京时间）</dd></div>
        <div><dt>统计周期</dt><dd>近 ${esc(META.window_weeks)} 周</dd></div>
      </dl>
      <section class="sheet-section">
        <h3>克制指数</h3>
        <p>仅展示指数大于 ${esc(CONFIG.min_exclusive_score)} 的对位，分数越高克制越强。</p>
      </section>
      <section class="sheet-section">
        <h3>信号</h3>
        ${Object.entries(sheetSignals).map(([key, text]) =>
          `<p><b>${esc(key)}</b>${esc(text)}</p>`).join('')}
      </section>
      <section class="sheet-section">
        <h3>置信度</h3>
        <p>基于参与统计的玩家数量，反映评分的可靠程度。</p>
        <div class="levels">${Object.entries(confidenceNames).map(([code, text]) =>
          `<span><strong>${esc(code)}</strong>${esc(text)}</span>`).join('')}</div>
      </section>
    </div>`;
  }

  function sampleHtml(data) {
    const hero = HEROES[state.hero];
    const opponent = HEROES[data.opponent];
    const playersText = Number(data.players).toLocaleString('zh-CN');
    const confCode = data.confidence;
    const confLabel = confidenceNames[confCode];
    const heroHtml = h => `<span class="sample-hero">
        <img src="${esc(h.portrait)}" alt="" width="32" height="32" loading="lazy" decoding="async">
        <span>${esc(h.zh)}</span>
      </span>`;
    return `<div class="sheet-sample">
      <div class="sample-matchup">
        ${heroHtml(hero)}<span class="sample-vs">对位</span>${heroHtml(opponent)}
      </div>
      <div class="sample-metrics">
        <div class="sample-metric">
          <span class="sample-label">样本人数</span>
          <strong class="sheet-sample-value">${playersText}</strong>
          <span class="sample-unit">名玩家参与该对位统计</span>
        </div>
        ${confCode && confLabel ? `<div class="sample-metric sample-metric-conf">
          <span class="sample-label">置信度</span>
          <span class="sample-confidence"><b>${esc(confCode)}</b><span>${esc(confLabel)}</span></span>
        </div>` : ''}
      </div>
    </div>`;
  }

  function modeFor(kind) {
    if (sheetMobile.matches) return 'sheet';
    if (kind === 'sample') return 'popover';
    if (kind === 'info') return 'dialog';
    return 'sheet';
  }

  function applyMode(mode) {
    sheetMode = mode;
    sheetEl.classList.toggle('is-sheet', mode === 'sheet');
    sheetEl.classList.toggle('is-popover', mode === 'popover');
    sheetEl.classList.toggle('is-dialog', mode === 'dialog');
    if (mode !== 'popover') {
      sheetEl.classList.remove('is-above');
      sheetEl.style.removeProperty('left');
      sheetEl.style.removeProperty('top');
      sheetEl.style.removeProperty('--anchor-x');
    }
  }

  function positionPopover() {
    if (sheetMode !== 'popover') return;
    const anchor = sheetTrigger;
    if (!anchor || !anchor.isConnected || !anchor.getClientRects().length) {
      closeSheet(false);
      return;
    }
    const rect = anchor.getBoundingClientRect();
    const viewportWidth = document.documentElement.clientWidth || window.innerWidth;
    const viewportHeight = window.innerHeight || document.documentElement.clientHeight;
    const gap = 10;
    const margin = 8;
    const width = sheetEl.offsetWidth;
    const height = sheetEl.offsetHeight;
    let left = rect.right - width;
    if (left < margin) left = rect.left;
    left = clamp(left, margin, Math.max(margin, viewportWidth - width - margin));
    let top = rect.bottom + gap;
    let above = false;
    if (top + height > viewportHeight - margin) {
      const aboveTop = rect.top - gap - height;
      if (aboveTop >= margin) {
        top = aboveTop;
        above = true;
      } else {
        top = Math.max(margin, viewportHeight - height - margin);
      }
    }
    sheetEl.style.left = Math.round(left) + 'px';
    sheetEl.style.top = Math.round(top) + 'px';
    sheetEl.classList.toggle('is-above', above);
    const anchorX = clamp(rect.left + rect.width / 2 - left, 18, Math.max(18, width - 18));
    sheetEl.style.setProperty('--anchor-x', Math.round(anchorX) + 'px');
  }

  function openSheet(kind, trigger) {
    sheetKind = kind;
    sheetTrigger = trigger;
    sheetTitle.textContent = {roster:'选择英雄', info:'数据说明', sample:'样本详情'}[kind] || '';

    if (kind === 'roster') {
      sheetBody.replaceChildren(sheetRoster);
    } else if (kind === 'info') {
      sheetBody.innerHTML = sheetInfoHtml();
    } else {
      sheetBody.innerHTML = sampleHtml(trigger.dataset);
    }

    const mode = modeFor(kind);
    applyMode(mode);
    sheetEl.showModal();

    if (mode === 'popover') {
      positionPopover();
      if (!sheetEl.open) return;
    }

    sheetBody.scrollTop = kind === 'roster' ? rosterScroll ?? 0 : 0;
    if (kind === 'roster' && rosterScroll === null) {
      el.heroGrid.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'});
    }

    const closeButton = sheetEl.querySelector('.sheet-close');
    (closeButton || sheetEl).focus({preventScroll:true});
  }

  function closeSheet(restoreFocus) {
    const kind = sheetKind;
    const trigger = sheetTrigger;
    const hadRoster = sheetBody.contains(sheetRoster);
    if (sheetEl.open) {
      if (hadRoster) rosterScroll = sheetBody.scrollTop;
      sheetEl.close();
    }
    if (hadRoster) {
      const workspace = document.querySelector('.workspace');
      if (workspace) workspace.prepend(sheetRoster);
    }
    sheetDrag = null;
    sheetSurface.classList.remove('is-dragging');
    sheetSurface.style.transform = '';
    sheetEl.classList.remove('is-sheet', 'is-popover', 'is-dialog', 'is-above');
    sheetEl.style.removeProperty('left');
    sheetEl.style.removeProperty('top');
    sheetEl.style.removeProperty('--anchor-x');
    sheetKind = null;
    sheetMode = 'sheet';
    sheetTrigger = null;
    pointerStartedInside = false;
    if (restoreFocus === false || !kind) return;
    if (trigger && trigger.isConnected && trigger.getClientRects().length) {
      trigger.focus({preventScroll:true});
    } else if (kind === 'sample' && el && el.detail) {
      el.detail.focus({preventScroll:true});
    }
  }

  function closeSample() {
    if (!sheetEl.open || sheetKind !== 'sample') return;
    closeSheet(false);
    if (el && el.detail) el.detail.focus({preventScroll:true});
  }

  sheetEl.addEventListener('cancel', e => {
    e.preventDefault();
    closeSheet();
  });
  sheetEl.addEventListener('pointerdown', function (e) {
    pointerStartedInside = e.target !== sheetEl;
  });
  sheetEl.addEventListener('click', function (e) {
    const onBackdrop = e.target === sheetEl && !pointerStartedInside;
    pointerStartedInside = false;
    if (onBackdrop) {
      closeSheet();
      return;
    }
    if (e.target.closest && e.target.closest('[data-sheet-close]')) closeSheet();
  });

  function sheetDragStart(e) {
    if (sheetMode !== 'sheet') return;
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (e.target.closest && e.target.closest('button')) return;
    if (sheetDrag) return;
    sheetDrag = {
      id: e.pointerId,
      startY: e.clientY,
      y: 0,
      lastY: e.clientY,
      lastT: Date.now(),
      vel: 0
    };
    sheetSurface.classList.add('is-dragging');
  }

  function sheetDragMove(e) {
    if (!sheetDrag || e.pointerId !== sheetDrag.id) return;
    var dy = e.clientY - sheetDrag.startY;
    if (dy <= 0) {
      sheetDrag.y = 0;
      sheetDrag.vel = 0;
      sheetSurface.style.transform = '';
      return;
    }
    var now = Date.now();
    var dt = now - sheetDrag.lastT;
    if (dt > 0) {
      sheetDrag.vel = (e.clientY - sheetDrag.lastY) / dt;
      sheetDrag.lastY = e.clientY;
      sheetDrag.lastT = now;
    }
    sheetDrag.y = dy;
    sheetSurface.style.transform = 'translateY(' + dy + 'px)';
  }

  function sheetDragEnd(e) {
    if (!sheetDrag || (e && e.pointerId !== sheetDrag.id)) return;
    var drag = sheetDrag;
    sheetDrag = null;
    sheetSurface.classList.remove('is-dragging');
    var shouldClose = drag.y > 96 || (drag.vel > 0.5 && drag.y > 24);
    sheetSurface.style.transform = '';
    if (shouldClose) closeSheet();
  }

  function handleViewportChange() {
    if (!sheetEl.open) return;
    const mode = modeFor(sheetKind);
    if (mode !== sheetMode) {
      applyMode(mode);
      if (mode === 'popover') positionPopover();
    } else if (mode === 'popover') {
      positionPopover();
    }
  }

  sheetGrab.addEventListener('pointerdown', sheetDragStart);
  sheetHead.addEventListener('pointerdown', sheetDragStart);
  window.addEventListener('pointermove', sheetDragMove, { passive: true });
  window.addEventListener('pointerup', sheetDragEnd);
  window.addEventListener('pointercancel', sheetDragEnd);
  window.addEventListener('resize', function () {
    if (sheetEl.open && sheetMode === 'popover') positionPopover();
  });
  sheetMobile.addEventListener('change', handleViewportChange);
