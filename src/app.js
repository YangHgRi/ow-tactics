
  const backTop = document.getElementById('back-top');
  function updateBackTop() {
    const show = narrow.matches && window.scrollY > window.innerHeight / 2;
    if (backTop.inert === show) backTop.inert = !show;
  }
  window.addEventListener('scroll', updateBackTop, {passive:true});
  window.addEventListener('resize', updateBackTop);
  backTop.addEventListener('click', () => {
    focusHero();
    window.scrollTo({top:0, behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
  });
  updateBackTop();

  const scrollTimers = new WeakMap();
  document.addEventListener('scroll', event => {
    const panel = event.target === document ? document.documentElement : event.target;
    panel.classList.add('is-scrolling');
    clearTimeout(scrollTimers.get(panel));
    scrollTimers.set(panel, setTimeout(() => {
      panel.classList.remove('is-scrolling');
      scrollTimers.delete(panel);
    }, 800));
  }, { capture: true, passive: true });

  el.roleTabs.addEventListener('click', e => {
    const btn = e.target.closest('[data-role]');
    if (!btn || btn.dataset.role === state.role) return;
    state.role = btn.dataset.role;
    state.subrole = 'all';
    rosterScroll = 0;
    sheetBody.scrollTop = 0;
    renderRoster();
    focusButton(el.roleTabs, 'data-role', state.role);
  });

  el.subroles.addEventListener('click', e => {
    const btn = e.target.closest('[data-subrole]');
    if (!btn || btn.dataset.subrole === state.subrole) return;
    state.subrole = btn.dataset.subrole;
    rosterScroll = 0;
    sheetBody.scrollTop = 0;
    renderSubroles();
    renderHeroGrid();
    focusButton(el.subroles, 'data-subrole', state.subrole);
  });

  el.heroGrid.addEventListener('click', e => {
    const btn = e.target.closest('[data-hero]');
    if (!btn) return;
    if (stacked.matches) closeSheet();
    chooseHero(btn.dataset.hero);
  });

  document.getElementById('info').onclick = e => openSheet('info', e.currentTarget);
  el.detail.addEventListener('click', function (e) {
    const btn = e.target.closest('button');
    if (!btn) return;
    const {dir, filter, players, dateAction, jump} = btn.dataset;
    if (btn.dataset.step) return history.go(Number(btn.dataset.step));
    if (btn.matches('.detail-portrait')) {
      if (!el.heroGrid.querySelector('[aria-pressed=true]')) {
        state.role = HEROES[state.hero].role;
        state.subrole = 'all';
        renderRoster();
      }
      if (stacked.matches) openSheet('roster', btn);
      const card = el.heroGrid.querySelector('[aria-pressed=true]');
      card.focus({preventScroll:true});
      card.scrollIntoView({block:'nearest'});
      return;
    }
    if (btn.matches('.back')) {
      openSheet('roster', btn);
      return;
    }
    if (dir || filter) {
      if (btn.getAttribute('aria-pressed') === 'true') return;
      if (dir) state.dir = dir;
      if (filter) {
        state.filter = filter;
        preference('filter', filter);
      }
      for (const option of btn.parentElement.children) option.setAttribute('aria-pressed', option === btn);
      el.detail.classList.remove('hero-change');
      renderResults();
      document.getElementById('query-status').textContent =
        `${CONFIG.labels[state.dir]}，${el.detail.querySelectorAll('.entry').length} 个对位`;
      revealResults();
      return;
    }
    if (players) return openSheet('sample', btn);
    if (dateAction) return selectDate(dateAction);
    if (jump) return chooseHero(jump, true);
  });

  function revealResults() {
    const controls = el.detail.querySelector('.query-controls');
    if (controls && el.detail.getBoundingClientRect().top < 0) el.detail.scrollIntoView();
  }

  stacked.addEventListener('change', closeSheet);
  narrow.addEventListener('change', renderDetail);
  const savedFilter = preference('filter');
  if (ROLE_CODES.includes(savedFilter)) state.filter = savedFilter;
  state.hero = [initialAnchor, preference('hero')].find(slug => Object.hasOwn(HEROES, slug))
    || ROLE_HEROES[ROLE_CODES[0]][0].slug;
  state.role = HEROES[state.hero].role;
  preference('hero', state.hero);
  renderLegend();
  renderRoster();
  useSnapshot(DATA.snapshot);
  enableOffline();
