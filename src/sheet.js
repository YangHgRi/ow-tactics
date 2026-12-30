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
  let sheetDrag = null;
  let rosterScroll = null;

  function collectedTime() {
    return new Date(META.collected_at).toLocaleString('sv-SE', {
      timeZone:'Asia/Shanghai', dateStyle:'short', timeStyle:'medium'
    });
  }

  function sheetInfoHtml() {
    return `<div class="sheet-stats">
      <div>采集时间 <span>${esc(collectedTime().slice(0,16))}（北京时间）</span></div>
      <div>统计周期 <span>近 ${esc(META.window_weeks)} 周</span></div>
      <h3>克制指数</h3>仅展示指数大于 ${CONFIG.min_exclusive_score} 的对位，分数越高克制越强。
      <h3>信号</h3>
      ${Object.entries(sheetSignals).map(([key,text]) => `<p><b>${key}</b>${text}</p>`).join('')}
      <h3>置信度</h3>基于参与统计的玩家数量，反映评分的可靠程度。
      <div class="levels">${Object.entries(confidenceNames).map(([code,text]) =>
        `<span><strong>${code}</strong>${text}</span>`).join('')}</div></div>`;
  }

  function openSheet(kind, players) {
    sheetTitle.textContent = {roster:'选择英雄', info:'数据说明', sample:'样本人数'}[kind];
    if (kind === 'roster') sheetBody.replaceChildren(sheetRoster);
    else sheetBody.innerHTML = kind === 'info' ? sheetInfoHtml() :
      `<div class="sheet-sample"><strong class="sheet-sample-value">${Number(players).toLocaleString('zh-CN')}</strong>名玩家参与该对位统计</div>`;
    sheetEl.showModal();
    sheetBody.scrollTop = kind === 'roster' ? rosterScroll ?? 0 : 0;
    if (kind === 'roster' && rosterScroll === null) {
      el.heroGrid.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'});
    }
  }

  function closeSheet() {
    if (!sheetEl.open) return;
    if (sheetBody.contains(sheetRoster)) rosterScroll = sheetBody.scrollTop;
    sheetEl.close();
    if (sheetBody.contains(sheetRoster)) document.querySelector('.workspace').prepend(sheetRoster);
    sheetDrag = null;
    sheetSurface.classList.remove('is-dragging');
    sheetSurface.style.transform = '';
  }

  sheetEl.addEventListener('cancel', e => {
    e.preventDefault();
    closeSheet();
  });
  sheetEl.addEventListener('click', function (e) {
    if (e.target === sheetEl) {
      closeSheet();
      return;
    }
    if (e.target.closest('[data-sheet-close]')) closeSheet();
  });

  function sheetDragStart(e) {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    if (e.target.closest('button')) return;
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
    if (shouldClose) {
      sheetSurface.style.transform = '';
      closeSheet();
    } else {
      sheetSurface.style.transform = '';
    }
  }

  sheetGrab.addEventListener('pointerdown', sheetDragStart);
  sheetHead.addEventListener('pointerdown', sheetDragStart);
  window.addEventListener('pointermove', sheetDragMove, { passive: true });
  window.addEventListener('pointerup', sheetDragEnd);
  window.addEventListener('pointercancel', sheetDragEnd);
