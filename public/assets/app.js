(() => {
  // Old single-page-site links such as /en/#/article/slug
  if (location.hash.startsWith('#/') && document.currentScript) {
    const s = document.createElement('script');
    s.src = document.currentScript.src.replace(/app\.js.*$/, 'legacy.js');
    document.head.append(s);
    return;
  }
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;

  // theme
  $('#theme')?.addEventListener('click', () => {
    const t = root.dataset.theme === 'dark' ? 'light' : 'dark';
    root.dataset.theme = t;
    localStorage.setItem('theme', t);
  });

  // mobile menu
  const menu = $('#menu'), nav = $('#nav'), header = $('.header');
  menu?.addEventListener('click', () => {
    const open = nav.classList.toggle('open');
    menu.setAttribute('aria-expanded', open);
    clear();
  });

  // home page: the header is see-through over the cover image until the page is scrolled
  function clear() {
    if (header && document.body.classList.contains('is-home')) {
      header.classList.toggle('clear', scrollY < 40 && !nav?.classList.contains('open'));
    }
  }
  addEventListener('scroll', clear, { passive: true });
  clear();

  // fade cards and tiles in as they scroll into view
  if ('IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const items = $$('.card, .cat-tile, .track, .section-head, .download')
      .filter(el => el.getBoundingClientRect().top > innerHeight);
    if (items.length) {
      root.classList.add('reveal');
      const io = new IntersectionObserver(entries => {
        let n = 0;
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          e.target.style.transitionDelay = `${Math.min(n++, 5) * 70}ms`;
          e.target.classList.add('in');
          e.target.addEventListener('transitionend', () => (e.target.style.transitionDelay = ''), { once: true });
          io.unobserve(e.target);
        }
      }, { rootMargin: '0px 0px -8% 0px' });
      items.forEach(el => { el.classList.add('rv'); io.observe(el); });
    }
  }

  // reading progress
  const bar = $('.progress');
  if (document.body.classList.contains('is-article') && bar) {
    const article = $('.prose');
    const update = () => {
      const r = article.getBoundingClientRect();
      const total = r.height - innerHeight;
      const p = total > 0 ? Math.min(1, Math.max(0, -r.top / total)) : 1;
      bar.style.transform = `scaleX(${p})`;
    };
    addEventListener('scroll', update, { passive: true });
    update();
  }

  // contents: open as a sidebar on wide screens, highlight the current section
  const toc = $('.toc details');
  if (toc) {
    const wide = matchMedia('(min-width: 1200px)');
    const sync = () => { if (wide.matches) toc.open = true; };
    sync(); wide.addEventListener?.('change', sync);
    const links = $$('a', toc), byId = new Map(links.map(l => [decodeURIComponent(l.hash.slice(1)), l]));
    const heads = [...byId.keys()].map(id => document.getElementById(id)).filter(Boolean);
    const setActive = () => {
      let cur = heads[0];
      for (const h of heads) { if (h.getBoundingClientRect().top < 120) cur = h; else break; }
      links.forEach(l => l.classList.toggle('active', byId.get(cur?.id) === l));
    };
    addEventListener('scroll', setActive, { passive: true }); setActive();
    links.forEach(l => l.addEventListener('click', () => { if (!wide.matches) toc.open = false; }));
  }

  // footnotes: preview on hover / focus, tap-to-preview on touch screens
  const refs = $$('.fn-ref a');
  if (refs.length) {
    let pop = null, owner = null, hideTimer;
    const goLabel = $('.prose')?.dataset.goNote || '→';
    const close = () => { pop?.remove(); pop = owner = null; };
    const open = a => {
      const note = document.getElementById(decodeURIComponent(a.hash.slice(1)));
      if (!note) return;
      close();
      owner = a;
      pop = document.createElement('div');
      pop.className = 'fn-pop';
      pop.setAttribute('role', 'tooltip');
      const c = note.cloneNode(true);
      c.removeAttribute('id');
      c.querySelectorAll('.fn-back,[id]').forEach(e => e.classList.contains('fn-back') ? e.remove() : e.removeAttribute('id'));
      pop.innerHTML = `<div>${c.innerHTML}</div><a class="fn-go" href="${a.hash}">${a.textContent} ${goLabel}</a>`;
      if (note.closest('[dir=ltr]') || note.getAttribute('dir') === 'ltr') pop.dir = 'ltr';
      document.body.append(pop);
      const r = a.getBoundingClientRect(), pw = pop.offsetWidth, ph = pop.offsetHeight;
      const left = Math.max(12, Math.min(innerWidth - pw - 12, r.left + r.width / 2 - pw / 2));
      const top = r.bottom + 10 + ph > innerHeight ? Math.max(12, r.top - ph - 10) : r.bottom + 10;
      Object.assign(pop.style, { left: left + 'px', top: top + 'px' });
      pop.addEventListener('mouseenter', () => clearTimeout(hideTimer));
      pop.addEventListener('mouseleave', () => (hideTimer = setTimeout(close, 200)));
    };
    const touch = matchMedia('(hover: none)').matches;
    refs.forEach(a => {
      a.addEventListener('mouseenter', () => { clearTimeout(hideTimer); if (!touch) open(a); });
      a.addEventListener('mouseleave', () => (hideTimer = setTimeout(close, 250)));
      a.addEventListener('focus', () => open(a));
      a.addEventListener('blur', () => (hideTimer = setTimeout(close, 250)));
      a.addEventListener('click', e => { if (touch && owner !== a) { e.preventDefault(); open(a); } else close(); });
    });
    document.addEventListener('click', e => { if (pop && !pop.contains(e.target) && !e.target.closest('.fn-ref')) close(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') close(); });
    addEventListener('scroll', () => { if (pop && !touch) close(); }, { passive: true });
  }

  // share
  const url = encodeURIComponent(location.href), title = encodeURIComponent(document.title);
  const shareUrls = {
    x: `https://twitter.com/intent/tweet?url=${url}&text=${title}`,
    facebook: `https://www.facebook.com/sharer/sharer.php?u=${url}`,
    whatsapp: `https://wa.me/?text=${title}%20${url}`,
  };
  $$('[data-share]').forEach(a => (a.href = shareUrls[a.dataset.share]));
  $$('[data-copy]').forEach(b => b.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(location.href); } catch { /* ignore */ }
    const old = b.innerHTML;
    b.textContent = '✓';
    setTimeout(() => (b.innerHTML = old), 1400);
  }));

  // category filter on the articles page
  const filters = $$('button.filter[data-filter]');
  if (filters.length && $('#list')) {
    const cards = $$('#list .card');
    const apply = f => {
      filters.forEach(b => b.classList.toggle('on', b.dataset.filter === f));
      cards.forEach(c => (c.hidden = f !== 'all' && c.dataset.cat !== f));
    };
    filters.forEach(b => b.addEventListener('click', () => {
      apply(b.dataset.filter);
      history.replaceState(null, '', b.dataset.filter === 'all' ? location.pathname : '#' + b.dataset.filter);
    }));
    const h = location.hash.slice(1);
    if (h && filters.some(b => b.dataset.filter === h)) apply(h);
  }

  // search: Pagefind (index built after the site, downloaded in small chunks per query).
  // Falls back to the bundled index.js when Pagefind has not been run.
  const q = $('#q');
  if (q) {
    const out = $('#results'), count = $('#count'), pre = out.dataset.pre;
    const chips = $$('#search-filters [data-scat]');
    let cat = { key: '', label: '' }, engine = null, seq = 0;
    const escH = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
    const escR = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const hl = (s, terms) => {
      let h = escH(s);
      terms.forEach(t => { h = h.replace(new RegExp(escR(escH(t)), 'gi'), m => `<mark>${m}</mark>`); });
      return h;
    };
    const loadScript = src => new Promise((res, rej) => {
      const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.head.append(s);
    });
    const loadEngine = async () => {
      if (engine) return engine;
      try {
        const pf = await import(new URL(pre + 'pagefind/pagefind.js', location.href).href);
        await pf.options({ excerptLength: 32 });
        pf.init();
        engine = { kind: 'pagefind', pf };
      } catch {
        await loadScript('index.js');
        engine = { kind: 'legacy', idx: window.SEARCH_INDEX.map(d => ({ ...d, lt: d.t.toLowerCase(), lx: d.x.toLowerCase(), le: d.e.toLowerCase() })) };
      }
      return engine;
    };
    const searchPagefind = async (pf, query) => {
      const r = await pf.search(query, cat.label ? { filters: { category: cat.label } } : {});
      const data = await Promise.all(r.results.slice(0, 40).map(x => x.data()));
      return {
        total: r.results.length,
        items: data.map(d => ({
          url: d.url, title: escH(d.meta.title), excerpt: d.excerpt,
          key: d.meta.catkey || '', cat: (d.filters.category || [])[0] || '', date: d.meta.date || '',
        })),
      };
    };
    const searchLegacy = (idx, query) => {
      const terms = query.toLowerCase().split(/\s+/).filter(t => t.length > 1);
      const res = [];
      for (const d of idx) {
        if (cat.key && d.k !== cat.key) continue;
        let score = 0, ok = true;
        for (const t of terms) {
          const inT = d.lt.includes(t), inE = d.le.includes(t), inX = d.lx.includes(t);
          if (!inT && !inE && !inX) { ok = false; break; }
          score += (inT ? 10 : 0) + (inE ? 3 : 0) + (inX ? 1 : 0);
        }
        if (ok && terms.length) res.push([score, d]);
      }
      res.sort((a, b) => b[0] - a[0]);
      const snip = d => {
        const i = d.lx.indexOf(terms[0]);
        if (i < 0) return d.e;
        const s = Math.max(0, i - 90);
        return (s ? '…' : '') + d.x.slice(s, i + 180).trim() + '…';
      };
      return {
        total: res.length,
        items: res.slice(0, 40).map(([, d]) => ({
          url: pre + d.u, title: hl(d.t, terms), excerpt: hl(snip(d), terms), key: d.k, cat: d.c, date: d.d,
        })),
      };
    };
    const run = async () => {
      const query = q.value.trim();
      const params = new URLSearchParams(location.search);
      query ? params.set('q', query) : params.delete('q');
      cat.key ? params.set('cat', cat.key) : params.delete('cat');
      history.replaceState(null, '', location.pathname + (params.toString() ? '?' + params : ''));
      const my = ++seq;
      if (!query) { out.innerHTML = ''; count.textContent = ''; return; }
      const e = await loadEngine();
      const { total, items } = e.kind === 'pagefind' ? await searchPagefind(e.pf, query) : searchLegacy(e.idx, query);
      if (my !== seq) return;  // a newer query has started
      count.textContent = total ? `${total} ${count.dataset.results}` : count.dataset.none;
      out.innerHTML = items.map(d => `
        <a class="result" href="${escH(d.url)}">
          ${d.cat || d.date ? `<div class="meta">${d.cat ? `<span class="chip cat-${escH(d.key)}">${escH(d.cat)}</span>` : ''}<time>${escH(d.date)}</time></div>` : ''}
          <h3>${d.title}</h3>
          <p>${d.excerpt}</p>
        </a>`).join('');
    };
    chips.forEach(b => b.addEventListener('click', () => {
      chips.forEach(c => c.classList.toggle('on', c === b));
      cat = { key: b.dataset.scat, label: b.dataset.label || '' };
      run();
    }));
    let timer;
    q.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 150); });
    const params = new URLSearchParams(location.search);
    const initCat = chips.find(c => c.dataset.scat && c.dataset.scat === params.get('cat'));
    if (initCat) { chips.forEach(c => c.classList.toggle('on', c === initCat)); cat = { key: initCat.dataset.scat, label: initCat.dataset.label }; }
    if (params.get('q')) { q.value = params.get('q'); run(); }
  }
})();
