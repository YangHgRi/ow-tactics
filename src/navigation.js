  // Store only a cursor in browser history; view state belongs to this page load.
  const visit = performance.timeOrigin;
  const views = [];
  let cursor = 0;
  const cleanUrl = location.href.split('#')[0];
  history.replaceState({visit, cursor}, '', cleanUrl);

  function saveView() {
    const offsets = {};
    for (const list of el.detail.querySelectorAll('[data-list]')) {
      if (list.scrollTop) offsets[list.dataset.list] = list.scrollTop;
    }
    views[cursor] = {...state, offsets, date:META.source_date, scroll:rosterScroll};
  }

  function historyButtons() {
    return `<nav class="journey" aria-label="英雄浏览历史">
      <button data-step="-1" title="上一个查看的英雄" aria-label="后退" ${cursor ? '' : 'disabled'}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 4 6 8l4 4"/></svg>
      </button>
      <button data-step="1" title="下一个查看的英雄" aria-label="前进" ${cursor < views.length-1 ? '' : 'disabled'}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M6 4 10 8l-4 4"/></svg>
      </button>
    </nav>`;
  }

  function chooseHero(slug, jump = false, anchor = false) {
    if (!Object.hasOwn(HEROES, slug) || slug === state.hero) return;
    saveView();
    views.length = ++cursor + 1;
    if (anchor) history.replaceState({visit,cursor}, '', cleanUrl);
    else history.pushState({visit,cursor}, '');
    if (jump) {
      state.role = HEROES[slug].role;
      state.subrole = 'all';
      rosterScroll = null;
    }
    state.hero = slug;
    preference('hero', slug);
    if (jump) renderRoster();
    else {
      for (const card of el.heroGrid.querySelectorAll('[data-hero]')) {
        const active = card.dataset.hero === slug;
        card.classList.toggle('is-active', active);
        card.setAttribute('aria-pressed', active);
      }
    }
    renderDetail();
    if (!stacked.matches && !jump) focusButton(el.heroGrid, 'data-hero', slug);
    else focusHero();
    revealResults();
  }

  function focusHero() {
    (el.detail.querySelector(stacked.matches ? '.back' : '.detail-name') || el.detail).focus({preventScroll:true});
  }

  window.addEventListener('popstate', event => {
    if (event.state?.visit !== visit || event.state.cursor === cursor) return;
    closeSheet();
    document.querySelector('dialog[open]')?.close();
    saveView();
    cursor = event.state.cursor;
    const {scroll, offsets, date, ...view} = views[cursor];
    rosterScroll = scroll;
    Object.assign(state, view);
    preference('hero', state.hero);
    preference('filter', state.filter);
    renderRoster();
    renderDetail();
    if (date === META.source_date) {
      for (const list of el.detail.querySelectorAll('[data-list]')) {
        list.scrollTop = offsets[list.dataset.list] || 0;
      }
    }
    focusHero();
  });

  window.addEventListener('hashchange', () => {
    if (!location.hash) return;
    const slug = location.hash.slice(1);
    if (Object.hasOwn(HEROES, slug) && slug !== state.hero) chooseHero(slug, true, true);
    else history.replaceState({visit,cursor}, '', cleanUrl);
  });

  document.addEventListener('keydown', event => {
    if (stacked.matches || event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey || document.querySelector('dialog[open]') ||
        event.target.closest('input, textarea, select, [contenteditable]')) return;
    if (/^[123]$/.test(event.key)) {
      el.roleTabs.querySelectorAll('button')[Number(event.key)-1]?.click();
      return;
    }
    if (!['ArrowLeft','ArrowRight'].includes(event.key)) return;
    const list = visibleHeroes();
    if (!list.length) return;
    event.preventDefault();
    const index = list.findIndex(hero => hero.slug === state.hero);
    const next = event.key === 'ArrowRight' ? index+1 : (index < 0 ? list.length : index)-1;
    chooseHero(list[(next+list.length)%list.length].slug);
    el.heroGrid.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'});
  });
