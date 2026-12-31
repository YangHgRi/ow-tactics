  function roleIcon(code) {
    return `<svg class="role-icon" aria-hidden="true"><use href="#role-${esc(code)}"/></svg>`;
  }

  function renderRoleTabs() {
    el.roleTabs.innerHTML = ROLES.map(function (r) {
      var active = r.code === state.role;
      return '<button type="button" class="role-tab" data-role="' + esc(r.code) + '" aria-pressed="' + active + '">' +
        roleIcon(r.code) +
        '<span class="role-tab-name">' + esc(r.zh) + '</span>' +
      '</button>';
    }).join('');
  }

  function renderSubroles() {
    var role = ROLE_BY_CODE[state.role];
    if (!role) { el.subroles.innerHTML = ''; return; }
    var chips = [{ key: 'all', label: '全部', en: 'All' }];
    (role.subroles || []).forEach(function (s) {
      chips.push({ key: s.zh, label: s.zh, en: s.en || '' });
    });
    el.subroles.innerHTML = chips.map(function (ch) {
      var active = state.subrole === ch.key;
      return '<button type="button" class="subrole-chip' + (active ? ' is-active' : '') + '" data-subrole="' + esc(ch.key) + '" aria-pressed="' + active + '" title="' + esc(ch.en || ch.label) + '">' +
        (ch.key === 'all' ? '' : roleIcon(ch.key)) +
        '<span>' + esc(ch.label) + '</span>' +
      '</button>';
    }).join('');
  }

  function renderHeroGrid() {
    var list = visibleHeroes();
    if (!list.length) {
      el.heroGrid.innerHTML = '<p class="col-empty">该子职责下暂无英雄。</p>';
      return;
    }
    el.heroGrid.innerHTML = list.map(function (h) {
      var active = h.slug === state.hero;
      return '<button type="button" class="hero-card-btn' + (active ? ' is-active' : '') + '" data-hero="' + esc(h.slug) + '" aria-pressed="' + active + '" title="' + esc(h.zh) + ' · ' + esc(h.subrole_zh) + '">' +
        '<span class="hero-portrait"><img src="' + esc(h.portrait) + '" alt="" width="96" height="96" loading="lazy" decoding="async"></span>' +
        '<span class="hero-name">' + esc(h.zh) + '</span>' +
      '</button>';
    }).join('');
  }

