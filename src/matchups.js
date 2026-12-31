  function renderEntry(entry) {
    const target = HEROES[entry.slug];
    const score = fmtScore(entry.score);
    const confidence = esc(entry.confidence_short);
    const players = Number(entry.players).toLocaleString('zh-CN');
    const signal = entry.signal ? '<span class="entry-tag">' + esc(entry.signal) + '</span>' : '';
    return `<div class="entry-row">
      <button type="button" class="entry" data-jump="${esc(entry.slug)}" aria-label="${esc(target.zh)}，${score}，${esc(entry.signal || CONFIG.signal_none_label || '无信号')}，查看该英雄">
        <img class="entry-portrait" src="${esc(target.portrait)}" alt="" width="38" height="38" loading="lazy" decoding="async">
        <span class="entry-main"><span class="entry-name">${esc(target.zh)}</span>${signal}
          <span class="track"><i style="width:${100 * entry.score / maxScore}%"></i></span>
        </span>
      </button>
      <button type="button" class="sample" data-players="${esc(entry.players)}" data-confidence="${confidence}" data-opponent="${esc(entry.slug)}"
        title="样本人数：${players}" aria-label="${esc(target.zh)}，置信度 ${confidence}，查看样本详情">
        <span class="entry-score">${score}<span class="entry-conf">${confidence}</span></span>
      </button>
    </div>`;
  }

  // Across dates, animate only the same opponent in the same direction.
  function transitionScores(previous, previousMax) {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    for (const dir of Object.keys(previous)) {
      const block = el.detail.querySelector('.dir-' + dir + '.direction-block');
      if (!block) continue;
      const scores = new Map(previous[dir].map(item => [item.slug, item.score]));
      for (const button of block.querySelectorAll('[data-jump]')) {
        const oldScore = scores.get(button.dataset.jump);
        if (!oldScore) continue;
        const bar = button.querySelector('.track i');
        const width = (100 * oldScore / previousMax) + '%';
        if (width !== bar.style.width) bar.animate([{width}, {width:bar.style.width}], {duration:140, easing:'ease-out'});
      }
    }
  }

  function renderDirection(hero, dir) {
    const badge = CONFIG.labels[dir];
    const title = dir === 'countered' ? '克制 ' + hero.zh + ' 的对手' : '被 ' + hero.zh + ' 克制的对手';
    const single = narrow.matches && state.filter !== 'all';
    const groups = new Map((single ? [state.filter] : ROLE_CODES).map(code => [code, []]));
    for (const item of current.get(hero.slug)[dir]) groups.get(HEROES[item.slug].role)?.push(item);
    const threshold = esc(CONFIG.min_exclusive_score);
    const columns = Array.from(groups, ([code, items]) => {
      const name = esc(ROLE_BY_CODE[code].zh);
      const body = items.length ? items.map(renderEntry).join('') :
        `<p class="col-empty">无指数大于 ${threshold} 的对位</p>`;
      return `<div class="role-col">
        <div class="role-col-head">${roleIcon(code)}<span class="role-col-name">${name}</span><span class="role-count" aria-hidden="true">${items.length}</span></div>
        <div class="entry-list" data-list="${dir}-${code}" role="group" aria-label="${esc(badge)} · ${name}，${items.length} 个对位">${body}</div>
      </div>`;
    }).join('');
    return `<section class="direction-block dir-${dir}${single ? ' single' : ''}" aria-label="${esc(badge + '：' + title)}">
      <h3 class="direction-badge" title="仅展示克制指数大于 ${threshold} 的对位">${esc(badge)}</h3>
      <div class="role-columns">${columns}</div>
    </section>`;
  }

  function filters(key, options) {
    return `<div class="filters" role="group" aria-label="${key === 'dir' ? '方向' : '对位职责'}">` +
      Object.entries(options).map(([value,label]) =>
        `<button class="${key}-${value}" data-${key}="${value}" aria-pressed="${state[key] === value}">${esc(label)}</button>`
      ).join('') + '</div>';
  }

  function renderResults() {
    closeSample();
    const hero = HEROES[state.hero];
    const results = el.detail.querySelector('.results');
    if (!current.has(hero.slug)) {
      results.innerHTML = `<div class="notice"><strong>该日期暂无${esc(hero.zh)}的对位数据</strong>请选择其他日期或英雄
        <button data-date-action="${DATA.snapshot.date}">返回最新数据</button></div>`;
      return;
    }
    results.innerHTML = narrow.matches ? renderDirection(hero, state.dir) :
      renderDirection(hero, 'countered') + renderDirection(hero, 'counterer');
  }

  function renderDetail() {
    if (pending) return;
    const hero = HEROES[state.hero];
    const context = META.source_date === DATA.snapshot.date ? '英雄克制速查' : META.source_date;
    document.title = `${hero.zh} · ${context} · OW Tactics`;
    const header = `<div class="detail-hero">
      ${historyButtons()}
      <button type="button" class="detail-portrait" title="在英雄列表中定位" aria-label="在英雄列表中定位${esc(hero.zh)}"><img src="${esc(hero.portrait)}" alt="" width="104" height="104"></button>
      <div class="detail-info"><h2 class="detail-name" tabindex="-1">${esc(hero.zh)}</h2>
        <span class="en-name">${esc(hero.en)}</span></div>
      <span class="role-chip">
        <span>${roleIcon(hero.role)}${esc(hero.role_zh)}</span>·
        <span>${roleIcon(hero.subrole_zh)}${esc(hero.subrole_zh)}</span>
      </span>
      <button class="back" aria-haspopup="dialog">更换英雄 ›</button></div>`;
    const controls = narrow.matches && current.has(hero.slug) ? filters('dir', CONFIG.labels) +
      filters('filter', {all:'全部', ...Object.fromEntries(ROLES.map(r => [r.code,r.zh]))}) : '';
    const changed = el.detail.dataset.hero && el.detail.dataset.hero !== hero.slug;
    el.detail.dataset.hero = hero.slug;
    if (changed) document.getElementById('query-status').textContent = `${hero.zh} · ${context}`;
    el.detail.classList.toggle('hero-change', !!changed);
    el.detail.innerHTML = `<div class="query-controls">${header}${controls}</div><div class="results"></div>`;
    renderResults();
  }
