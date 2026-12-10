(() => {
  'use strict';

  const dataElement = document.getElementById('reader-data');
  if (!dataElement) return;
  const data = JSON.parse(dataElement.textContent);
  const root = document.documentElement;
  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];
  const agentHosted = Boolean($('meta[name="reader-agent-session"]')?.content);
  root.classList.toggle('agent-mode', agentHosted);
  const PREFIX = 'nature-browser-reader';
  const paperKey = name => `${PREFIX}:${data.paperKey}:${name}`;

  /* ------------------------------------------------------------ storage */
  let storageAvailable = true;
  const store = {
    get(key, fallback) {
      try {
        const raw = localStorage.getItem(key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch {
        storageAvailable = false;
        return fallback;
      }
    },
    set(key, value) {
      try {
        const tracked = key === paperKey('notes') || key === paperKey('highlights') || key === PREFIX + ':favorites';
        const previous = tracked ? this.get(key, []) : null;
        localStorage.setItem(key, JSON.stringify(value));
        storageAvailable = true;
        if (tracked) document.dispatchEvent(new CustomEvent('reader:saved', {detail:{key, previous, value}}));
      } catch {
        storageAvailable = false;
      }
    },
  };

  /* ------------------------------------------------------------ shared state */
  const blocks = new Map(data.blocks.map(block => [block.id, block]));
  const order = data.blocks.map(block => block.id);
  const orderIndex = new Map(order.map((id, index) => [id, index]));
  const sections = new Map($$('[data-source-block]').map(section => [section.dataset.sourceBlock, section]));
  const sectionList = order.map(id => sections.get(id)).filter(Boolean);
  const reading = $('#reading');
  const guide = $('#guide');
  const topbar = $('.topbar');
  const settings = Object.assign({
    language: 'bi', theme: 'ivory', fontSize: 17, layout: 'stack', terms: true, ids: true,
    split: 57, focus: false, follow: true,
  }, store.get(`${PREFIX}:settings`, {}));
  let language = 'bi';
  let selectedBlock = null;
  let spyBlock = order[0] ?? null;

  const L = (zh, en) => (language === 'en' ? en : zh);
  const sourceLabel = id => {
    const block = blocks.get(id);
    return block ? L(block.label.zh, block.label.en) : id;
  };
  const saveSettings = () => store.set(`${PREFIX}:settings`, settings);
  const isSplit = () => matchMedia('(min-width: 900px)').matches;
  const scroller = () => (isSplit() ? reading : document.scrollingElement);
  const paperTitle = () => (language === 'en' ? data.paper.title || data.paper.title_zh : data.paper.title_zh || data.paper.title) || document.title;

  function node(tag, props = {}, ...children) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(props)) {
      if (name === 'dataset') Object.assign(element.dataset, value);
      else if (name in element && typeof value !== 'string') element[name] = value;
      else if (name === 'className' || name === 'textContent' || name === 'type' || name === 'value' || name === 'href' || name === 'id' || name === 'title') element[name] = value;
      else element.setAttribute(name, value);
    }
    element.append(...children.filter(child => child !== null && child !== undefined && child !== false));
    return element;
  }

  function uiSpan(zh, en) {
    const fragment = document.createDocumentFragment();
    fragment.append(node('span', { 'data-ui': 'zh' }, zh), node('span', { 'data-ui': 'en' }, en));
    return fragment;
  }

  /* ------------------------------------------------------------ toast */
  const toast = $('#toast');
  let toastTimer = 0;
  function showToast(message, action = null, timeout = 3200) {
    clearTimeout(toastTimer);
    toast.replaceChildren(node('span', { textContent: message }));
    if (action) {
      const button = node('button', { type: 'button', textContent: action.label });
      button.addEventListener('click', () => { toast.hidden = true; action.run(); });
      toast.append(button);
    }
    toast.hidden = false;
    toastTimer = setTimeout(() => { toast.hidden = true; }, timeout);
  }

  async function copyText(text, message) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const area = node('textarea', { value: text });
      area.style.cssText = 'position:fixed;opacity:0;pointer-events:none';
      (document.querySelector('dialog[open]') || document.body).append(area);
      area.select();
      document.execCommand('copy');
      area.remove();
    }
    showToast(message);
  }

  /* ------------------------------------------------------------ tabs */
  const tabs = $$('[role="tab"][data-panel]');
  let activeTab = 'overview';
  function selectTab(target, focus = false) {
    const previous = activeTab;
    const scrolled = isSplit() ? guide.scrollTop : $('.guide-inner').scrollTop;
    activeTab = target;
    $('#agent-open').setAttribute('aria-pressed', String(target === 'agent'));
    for (const tab of tabs) {
      const selected = tab.dataset.panel === target;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
      document.getElementById(tab.getAttribute('aria-controls')).hidden = !selected;
      if (selected) {
        const strip = tab.parentElement;
        const outer = strip.getBoundingClientRect();
        const inner = tab.getBoundingClientRect();
        if (inner.right > outer.right) strip.scrollLeft += inner.right - outer.right;
        else if (inner.left < outer.left) strip.scrollLeft += inner.left - outer.left;
        if (focus) tab.focus({ preventScroll: true });
      }
    }
    if (!isSplit()) root.classList.add('sheet-open');
    if (target === 'close' && settings.follow) showClose(spyBlock, false);
    document.dispatchEvent(new CustomEvent('reader:panel', { detail: { target, previous, scrolled } }));
  }
  const closeSheet = () => root.classList.remove('sheet-open');
  $$('[data-close-sheet]').forEach(button => button.addEventListener('click', closeSheet));
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => selectTab(tab.dataset.panel));
    tab.addEventListener('keydown', event => {
      const step = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 }[event.key];
      const edge = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : null;
      if (step === undefined && edge === null) return;
      event.preventDefault();
      const next = edge ?? (index + step + tabs.length) % tabs.length;
      selectTab(tabs[next].dataset.panel, true);
    });
  });

  /* ------------------------------------------------------------ navigation */
  function sourceId(fragment) {
    const match = /^#(?:source|translation|block)-([A-Za-z][A-Za-z0-9_-]*)$/.exec(fragment || '');
    return match && blocks.has(match[1]) ? match[1] : null;
  }

  function markSelected(id) {
    sections.get(selectedBlock)?.classList.remove('is-current');
    selectedBlock = id;
    sections.get(id)?.classList.add('is-current');
    notes.followSelection(id);
  }

  function goTo(id, { updateAddress = true, flash = true, block = 'start' } = {}) {
    const section = sections.get(id);
    if (!section) return;
    markSelected(id);
    showClose(id, false);
    if (updateAddress) {
      try { history.replaceState(null, '', `#source-${id}`); } catch { /* file:// may refuse */ }
    }
    section.scrollIntoView({ block, inline: 'nearest' });
    if (flash) {
      section.classList.remove('flash');
      void section.offsetWidth;
      section.classList.add('flash');
    }
  }

  function step(delta) {
    const base = selectedBlock && isNearView(selectedBlock) ? selectedBlock : spyBlock;
    const index = Math.min(order.length - 1, Math.max(0, (orderIndex.get(base) ?? -1) + delta));
    goTo(order[index], { block: 'center' });
  }

  function isNearView(id) {
    const rect = sections.get(id)?.getBoundingClientRect();
    return rect && rect.bottom > 0 && rect.top < innerHeight;
  }

  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const read = event.target.closest('[data-read-block]');
    if (read) { inspect(read.dataset.readBlock); return; }
    const write = event.target.closest('[data-note-block]');
    if (write) { notes.startNote({ sourceId: write.dataset.noteBlock }); return; }
    const copy = event.target.closest('[data-copy-block]');
    if (copy) { copyBlock(copy.dataset.copyBlock); return; }
    const link = event.target.closest('a[href^="#"]');
    if (!link) return;
    const href = link.getAttribute('href');
    const id = sourceId(href);
    const target = id ? null : document.getElementById(href.slice(1));
    if (!id && !target) return;
    event.preventDefault();
    closeToc();
    if (!isSplit()) closeSheet();
    if (id) goTo(id);
    else target.scrollIntoView({ block: 'start' });
  });
  window.addEventListener('hashchange', () => {
    if (location.hash === '#quality') return selectTab('quality');
    const id = sourceId(location.hash);
    if (id) goTo(id, { updateAddress: false });
  });

  function copyBlock(id) {
    const section = sections.get(id);
    if (!section) return;
    const parts = [];
    const original = $('.original, .equation-row', section);
    const translation = $('.translation', section);
    if (original?.classList.contains('equation-row')) parts.push($('.equation-tex', original).dataset.latex);
    else if ((language !== 'zh' || !translation) && original) parts.push(plainText(original).trim());
    if (language !== 'en' && translation) parts.push(plainText(translation).trim());
    copyText(`${parts.join('\n\n')}\n\n—— ${citeShort(id)}`, L('这段已复制，末尾带着出处', 'Passage copied, with its source'));
  }

  function citeShort(id) {
    const paper = data.paper;
    const first = paper.authors[0] ? `${paper.authors[0].split(/\s+/).pop()}${paper.authors.length > 1 ? ' et al.' : ''}` : '';
    const head = [first, paper.year].filter(Boolean).join(', ');
    return [head, paper.title || paper.title_zh, sourceLabel(id)].filter(Boolean).join(' · ');
  }

  /* ------------------------------------------------------------ close reading */
  const closeCards = new Map($$('[data-close-block]').map(card => [card.dataset.closeBlock, card]));
  const closeIds = order.filter(id => closeCards.has(id));
  const closeSelect = $('#close-select');
  const closePrev = $('#close-prev');
  const closeNext = $('#close-next');
  const closeFollow = $('#close-follow');
  const closePosition = $('#close-position');
  let closeCurrent = closeIds[0];

  function fillCloseOptions() {
    closeSelect.replaceChildren(...closeIds.map(id => new Option(sourceLabel(id), id)));
    closeSelect.value = closeCurrent ?? '';
  }

  function showClose(id, fromUser = true) {
    if (!closeCards.has(id)) return;
    if (!fromUser && closeCurrent === id) return;
    closeCurrent = id;
    for (const [cardId, card] of closeCards) card.hidden = cardId !== id;
    closeSelect.value = id;
    const index = closeIds.indexOf(id);
    closePrev.disabled = index <= 0;
    closeNext.disabled = index >= closeIds.length - 1;
    closePosition.textContent = `${index + 1} / ${closeIds.length}`;
  }

  function inspect(id) {
    selectTab('close');
    showClose(id);
    markSelected(id);
  }

  function closeNavigate(index) {
    const id = closeIds[index];
    if (!id) return;
    showClose(id);
    if (isSplit()) goTo(id, { block: 'center' });
    else markSelected(id);
  }

  closePrev.addEventListener('click', () => closeNavigate(closeIds.indexOf(closeCurrent) - 1));
  closeNext.addEventListener('click', () => closeNavigate(closeIds.indexOf(closeCurrent) + 1));
  closeSelect.addEventListener('change', () => closeNavigate(closeIds.indexOf(closeSelect.value)));
  closeFollow.checked = settings.follow;
  closeFollow.addEventListener('change', () => {
    settings.follow = closeFollow.checked;
    saveSettings();
    if (settings.follow) showClose(spyBlock, false);
  });
  $$('.excerpt').forEach(excerpt => excerpt.addEventListener('click', event => {
    if (!event.target.closest('.ref-marker')) excerpt.classList.toggle('expanded');
  }));

  /* ------------------------------------------------------------ scroll spy, progress, position */
  const progressBar = $('#progress-bar');
  const tocStat = $('#toc-stat');
  const tocLinks = $$('[data-toc-block]');
  const tocPages = $$('[data-toc-page]');
  const headingIds = order.filter(id => blocks.get(id).type === 'heading');
  let furthest = store.get(paperKey('progress'), 0);
  let positionTimer = 0;
  let spyFrame = 0;

  function topVisible() {
    const limit = (isSplit() ? reading.getBoundingClientRect().top : topbar.getBoundingClientRect().bottom) + 90;
    let low = 0;
    let high = sectionList.length - 1;
    let found = 0;
    while (low <= high) {
      const mid = (low + high) >> 1;
      if (sectionList[mid].getBoundingClientRect().bottom > limit) { found = mid; high = mid - 1; } else low = mid + 1;
    }
    return sectionList[found]?.dataset.sourceBlock ?? null;
  }

  function scrollFraction() {
    const element = scroller();
    const max = element.scrollHeight - element.clientHeight;
    return max > 0 ? Math.min(1, element.scrollTop / max) : 1;
  }

  function updateSpy() {
    spyFrame = 0;
    const fraction = scrollFraction();
    progressBar.style.width = `${(fraction * 100).toFixed(2)}%`;
    if (fraction > furthest + 0.005) {
      furthest = fraction;
      store.set(paperKey('progress'), Math.round(furthest * 1000) / 1000);
    }
    const id = topVisible();
    if (!id) return;
    spyBlock = id;
    const index = orderIndex.get(id);
    const heading = [...headingIds].reverse().find(headingId => orderIndex.get(headingId) <= index);
    for (const link of tocLinks) link.classList.toggle('active', link.dataset.tocBlock === heading);
    const page = blocks.get(id).page;
    for (const chip of tocPages) chip.classList.toggle('active', Number(chip.dataset.tocPage) === page);
    const pages = tocPages.length;
    tocStat.textContent = L(`读到第 ${page || '?'} 页，${Math.round(fraction * 100)}%`, `p. ${page || '?'}, ${Math.round(fraction * 100)}% read`);
    if (settings.follow && activeTab === 'close') showClose(id, false);
    clearTimeout(positionTimer);
    positionTimer = setTimeout(() => store.set(paperKey('position'), id), 500);
  }

  function onScroll() {
    if (!spyFrame) spyFrame = requestAnimationFrame(updateSpy);
    hidePopovers();
  }
  reading.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  /* ------------------------------------------------------------ toolbar: language, size, theme */
  const languageButtons = $$('[data-set-language]');
  function keepAnchor(change) {
    const anchor = topVisible();
    change();
    if (anchor) requestAnimationFrame(() => sections.get(anchor)?.scrollIntoView({ block: 'start' }));
  }

  function setLanguage(value, keep = true) {
    const apply = () => {
      language = value;
      settings.language = value;
      root.dataset.language = value;
      root.lang = value === 'en' ? 'en' : 'zh-Hans';
      for (const button of languageButtons) button.setAttribute('aria-pressed', String(button.dataset.setLanguage === value));
      fillCloseOptions();
      notes.refreshLanguage();
      document.dispatchEvent(new CustomEvent('reader:language', { detail: value }));
      search.refresh();
      updateSpy();
    };
    if (keep) keepAnchor(apply); else apply();
    saveSettings();
  }
  languageButtons.forEach(button => button.addEventListener('click', () => setLanguage(button.dataset.setLanguage)));

  function setFont(size) {
    settings.fontSize = Math.min(24, Math.max(13, size));
    keepAnchor(() => root.style.setProperty('--reading-size', `${settings.fontSize}px`));
    $('#font-size-value').textContent = String(settings.fontSize);
    saveSettings();
  }
  $$('[data-font-step]').forEach(button => button.addEventListener('click', () => setFont(settings.fontSize + Number(button.dataset.fontStep))));

  const themeButtons = $$('[data-set-theme]');
  function setTheme(value) {
    settings.theme = value;
    root.dataset.theme = value;
    for (const button of themeButtons) button.setAttribute('aria-pressed', String(button.dataset.setTheme === value));
    saveSettings();
  }
  themeButtons.forEach(button => button.addEventListener('click', () => setTheme(button.dataset.setTheme)));

  const focusToggle = $('#focus-toggle');
  function setFocus(value) {
    settings.focus = value;
    root.classList.toggle('focus-mode', value);
    focusToggle.setAttribute('aria-pressed', String(value));
    saveSettings();
  }
  focusToggle.addEventListener('click', () => keepAnchor(() => setFocus(!settings.focus)));

  /* ------------------------------------------------------------ menus */
  const openMenus = new Set();
  function toggleMenu(button, menu, force) {
    const open = force ?? menu.hidden;
    menu.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
    if (open) {
      const rect = button.getBoundingClientRect();
      menu.style.top = `${rect.bottom + 6}px`;
      const width = menu.offsetWidth;
      menu.style.left = `${Math.max(8, Math.min(innerWidth - width - 8, rect.left))}px`;
      openMenus.add([button, menu]);
    }
  }
  function closeMenus(except) {
    for (const pair of [...openMenus]) {
      if (pair[1] === except) continue;
      pair[1].hidden = true;
      pair[0].setAttribute('aria-expanded', 'false');
      openMenus.delete(pair);
    }
  }
  document.addEventListener('pointerdown', event => {
    if (!event.target.closest('.menu, #more-toggle')) closeMenus();
    if (!event.target.closest('.popover, mark.hl')) hidePopovers();
    if (!event.target.closest('.term, .term-tip')) termTip.hidden = true;
  });

  const moreToggle = $('#more-toggle');
  const moreMenu = $('#more-menu');
  moreToggle.addEventListener('click', () => { closeMenus(moreMenu); toggleMenu(moreToggle, moreMenu); });
  const optSide = $('#opt-side');
  const optTerms = $('#opt-terms');
  const optIds = $('#opt-ids');
  function applyOptions() {
    root.dataset.layout = settings.layout;
    root.classList.toggle('hide-terms', !settings.terms);
    root.classList.toggle('hide-ids', !settings.ids);
    optSide.checked = settings.layout === 'side';
    optTerms.checked = settings.terms;
    optIds.checked = settings.ids;
  }
  optSide.addEventListener('change', () => { settings.layout = optSide.checked ? 'side' : 'stack'; keepAnchor(applyOptions); saveSettings(); });
  optTerms.addEventListener('change', () => { settings.terms = optTerms.checked; applyOptions(); saveSettings(); });
  optIds.addEventListener('change', () => { settings.ids = optIds.checked; applyOptions(); saveSettings(); });
  $('#print-page').addEventListener('click', () => { closeMenus(); print(); });

  const keysDialog = $('#keys-dialog');
  $('#open-keys').addEventListener('click', () => { closeMenus(); keysDialog.showModal(); });
  $$('[data-close-dialog]').forEach(button => button.addEventListener('click', () => button.closest('dialog').close()));
  $$('dialog').forEach(dialog => dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); }));

  /* ------------------------------------------------------------ citations */
  function citation(style) {
    return window.CitationFormats.format([data.paper],style).text;
  }

  /* ------------------------------------------------------------ contents drawer */
  const tocToggle = $('#toc-toggle');
  const tocDrawer = $('#toc-drawer');
  const scrim = $('#scrim');
  function openToc(open) {
    tocDrawer.classList.toggle('open', open);
    scrim.hidden = !open;
    tocToggle.setAttribute('aria-expanded', String(open));
    if (open) {
      updateSpy();
      ($('.toc-link.active', tocDrawer) || $('.toc-link', tocDrawer))?.focus({ preventScroll: false });
    }
  }
  function closeToc() { if (tocDrawer.classList.contains('open')) openToc(false); }
  tocToggle.addEventListener('click', () => openToc(!tocDrawer.classList.contains('open')));
  scrim.addEventListener('click', closeToc);

  /* ------------------------------------------------------------ splitter */
  const splitter = $('#splitter');
  function setSplit(value) {
    settings.split = Math.min(75, Math.max(32, value));
    root.style.setProperty('--split', `${settings.split}%`);
  }
  splitter.addEventListener('pointerdown', event => {
    event.preventDefault();
    splitter.setPointerCapture(event.pointerId);
    splitter.classList.add('dragging');
    const layout = splitter.parentElement.getBoundingClientRect();
    const move = moveEvent => setSplit((moveEvent.clientX - layout.left) / layout.width * 100);
    const stop = () => {
      splitter.classList.remove('dragging');
      splitter.removeEventListener('pointermove', move);
      splitter.removeEventListener('pointerup', stop);
      saveSettings();
    };
    splitter.addEventListener('pointermove', move);
    splitter.addEventListener('pointerup', stop);
  });
  splitter.addEventListener('keydown', event => {
    const delta = { ArrowLeft: -2, ArrowRight: 2 }[event.key];
    if (!delta) return;
    event.preventDefault();
    setSplit(settings.split + delta);
    saveSettings();
  });

  /* ------------------------------------------------------------ figures and lightbox */
  $$('img[data-same-as]').forEach(image => {
    const original = document.getElementById(`figimg-${image.dataset.sameAs}`);
    if (original) image.src = original.src;
  });
  const lightbox = $('#lightbox');
  const lightboxImage = $('#lightbox-img');
  document.addEventListener('click', event => {
    const image = event.target.closest('img[data-zoom]');
    if (!image) return;
    const figureId = image.dataset.zoom;
    const section = image.closest('[data-source-block]');
    const captionSource = section ? ($(language === 'zh' ? '.translation' : '.original', section) || $('.original, .translation', section)) : image.closest('figure')?.querySelector('figcaption');
    lightboxImage.src = image.src;
    lightboxImage.alt = image.alt;
    $('#lightbox-title').textContent = figureId;
    $('#lightbox-caption').textContent = captionSource?.textContent.trim() ?? '';
    lightbox.classList.remove('zoomed');
    lightbox.showModal();
  });
  lightboxImage.addEventListener('click', () => lightbox.classList.toggle('zoomed'));

  /* ------------------------------------------------------------ glossary tooltip */
  const termTip = $('#term-tip');
  function showTerm(element) {
    if (!settings.terms) return;
    const entry = data.glossary[Number(element.dataset.term)];
    if (!entry) return;
    const note = language === 'bi' ? [entry.note.zh, entry.note.en].filter(Boolean).join('\n')
      : (language === 'en' ? entry.note.en || entry.note.zh : entry.note.zh || entry.note.en);
    termTip.replaceChildren(
      node('strong', {}, entry.term || entry.translation, entry.term && entry.translation ? node('span', { className: 'tip-zh', textContent: `  ${entry.translation}` }) : null),
      note ? node('p', { textContent: note }) : null,
    );
    termTip.hidden = false;
    const rect = element.getBoundingClientRect();
    const tipRect = termTip.getBoundingClientRect();
    const top = rect.bottom + 8 + tipRect.height > innerHeight ? rect.top - tipRect.height - 8 : rect.bottom + 8;
    termTip.style.top = `${Math.max(8, top)}px`;
    termTip.style.left = `${Math.max(8, Math.min(innerWidth - tipRect.width - 8, rect.left))}px`;
  }
  document.addEventListener('mouseover', event => {
    const term = event.target.closest('.term');
    if (term) showTerm(term);
  });
  document.addEventListener('mouseout', event => {
    if (event.target.closest('.term') && !event.relatedTarget?.closest?.('.term-tip')) termTip.hidden = true;
  });
  document.addEventListener('focusin', event => {
    const term = event.target.closest?.('.term');
    if (term) showTerm(term);
  });
  document.addEventListener('focusout', event => { if (event.target.closest?.('.term')) termTip.hidden = true; });

  /* ------------------------------------------------------------ text offsets */
  function textNodes(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, {
      acceptNode: textNode => (textNode.parentElement.closest('.math-lines') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
    });
    const list = [];
    while (walker.nextNode()) list.push(walker.currentNode);
    return list;
  }
  const plainText = element => textNodes(element).map(textNode => textNode.data).join('');
  const visibleNode = text => text.parentElement.closest('.reader-math') || text;

  function rangeOffsets(element, range) {
    let total = 0;
    let start = null;
    let end = null;
    let firstHit = null;
    let lastHit = null;
    for (const textNode of textNodes(element)) {
      if (range.startContainer === textNode) start = total + range.startOffset;
      if (range.endContainer === textNode) end = total + range.endOffset;
      if (range.intersectsNode(visibleNode(textNode))) {
        if (firstHit === null) firstHit = total;
        lastHit = total + textNode.length;
      }
      total += textNode.length;
    }
    start ??= firstHit;
    end ??= lastHit;
    return start === null || end === null || end <= start ? null : { start, end };
  }

  function locate(element, start, end, text) {
    const content = plainText(element);
    if (content.slice(start, end) === text) return { start, end };
    let best = null;
    for (let index = content.indexOf(text); index !== -1; index = content.indexOf(text, index + 1)) {
      if (best === null || Math.abs(index - start) < Math.abs(best - start)) best = index;
    }
    return best === null ? null : { start: best, end: best + text.length };
  }

  function wrapOffsets(element, start, end, make) {
    let total = 0;
    const pieces = [];
    for (const textNode of textNodes(element)) {
      const from = Math.max(start, total);
      const to = Math.min(end, total + textNode.length);
      if (from < to) pieces.push([textNode, from - total, to - total]);
      total += textNode.length;
    }
    return pieces.map(([textNode, from, to]) => {
      let target = visibleNode(textNode);
      if (target === textNode) {
        if (from > 0) target = target.splitText(from);
        if (to - from < target.length) target.splitText(to - from);
      }
      const wrapper = make();
      target.replaceWith(wrapper);
      wrapper.append(target);
      return wrapper;
    });
  }

  function partElement(blockId, part) {
    return document.getElementById(`${part === 'translation' ? 'translation' : 'source'}-${blockId}`);
  }

  /* ------------------------------------------------------------ highlights */
  const highlights = {
    list: [],
    load() {
      const saved = store.get(paperKey('highlights'), []);
      this.list = Array.isArray(saved) ? saved.filter(validHighlight) : [];
      this.list.forEach(item => this.paint(item));
    },
    save() { store.set(paperKey('highlights'), this.list); },
    paint(item) {
      const element = partElement(item.blockId, item.part);
      if (!element) return false;
      const spot = locate(element, item.start, item.end, item.text);
      if (!spot) return false;
      item.start = spot.start;
      item.end = spot.end;
      wrapOffsets(element, spot.start, spot.end, () => {
        const mark = node('mark', { className: 'hl' });
        mark.dataset.hl = item.id;
        mark.dataset.color = item.color;
        if (notes.linked(item.id)) mark.classList.add('has-note');
        return mark;
      });
      return true;
    },
    unpaint(id) {
      const marks = $$(`mark.hl[data-hl="${CSS.escape(id)}"]`);
      const parents = new Set(marks.map(mark => mark.parentNode));
      marks.forEach(mark => mark.replaceWith(...mark.childNodes));
      parents.forEach(parent => parent.normalize());
    },
    add(selection, color) {
      const item = { id: newId('hl'), ...selection, color, created: new Date().toISOString() };
      this.list.push(item);
      this.paint(item);
      this.save();
      notes.render();
      return item;
    },
    recolor(id, color) {
      const item = this.list.find(entry => entry.id === id);
      if (!item) return;
      item.color = color;
      $$(`mark.hl[data-hl="${CSS.escape(id)}"]`).forEach(mark => { mark.dataset.color = color; });
      this.save();
      notes.render();
    },
    remove(id) {
      this.unpaint(id);
      this.list = this.list.filter(entry => entry.id !== id);
      this.save();
      notes.render();
    },
    refreshLinks() {
      for (const mark of $$('mark.hl')) mark.classList.toggle('has-note', notes.linked(mark.dataset.hl));
    },
  };

  function newId(prefix) {
    return `${prefix}-${globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`}`;
  }

  function validHighlight(item) {
    return item && typeof item.id === 'string' && /^[A-Za-z0-9-]{1,90}$/.test(item.id)
      && typeof item.blockId === 'string' && /^[A-Za-z][A-Za-z0-9_-]*$/.test(item.blockId)
      && (item.part === 'original' || item.part === 'translation')
      && Number.isInteger(item.start) && Number.isInteger(item.end) && item.end > item.start
      && typeof item.text === 'string' && item.text.length > 0 && item.text.length <= 5000
      && ['yellow', 'green', 'blue', 'pink'].includes(item.color);
  }

  /* ------------------------------------------------------------ selection tools */
  const selectionPop = $('#selection-pop');
  const markPop = $('#mark-pop');
  let pendingSelection = null;
  let activeMark = null;
  let searchSelecting = false;
  let agentPassage = null;

  function hidePopovers() {
    selectionPop.hidden = true;
    markPop.hidden = true;
  }

  function askAbout(excerpt) {
    agentPassage = excerpt?.blockId ?? spyBlock;
    if (settings.focus) setFocus(false);
    selectTab('agent');
    guide.scrollTop = 0;
    if (excerpt) document.dispatchEvent(new CustomEvent('reader:attach-passage', { detail: excerpt }));
    else $('#agent-question').focus({ preventScroll: true });
  }

  $('#agent-open').addEventListener('click', () => askAbout());
  $('#agent-current').addEventListener('click', () => {
    const id = isSplit() ? spyBlock : agentPassage ?? spyBlock;
    const section = sections.get(id);
    const preferred = language === 'zh' ? '.translation' : '.original';
    const part = section?.querySelector(preferred) ?? section?.querySelector('.original, .translation, .equation-tex');
    if (part) askAbout({ blockId: id, text: part.dataset.latex || plainText(part) });
  });

  function place(pop, rect) {
    pop.hidden = false;
    const width = pop.offsetWidth;
    const height = pop.offsetHeight;
    const top = rect.top - height - 8 < 60 ? rect.bottom + 8 : rect.top - height - 8;
    pop.style.top = `${Math.max(56, Math.min(innerHeight - height - 8, top))}px`;
    pop.style.left = `${Math.max(8, Math.min(innerWidth - width - 8, rect.left + rect.width / 2 - width / 2))}px`;
  }

  function readSelection() {
    const selection = getSelection();
    if (!selection.rangeCount || selection.isCollapsed) return null;
    const range = selection.getRangeAt(0);
    const selector = '.original, .translation, .equation-row';
    const startPart = range.startContainer.parentElement?.closest(selector);
    const endPart = range.endContainer.parentElement?.closest(selector);
    const part = startPart && startPart === endPart ? startPart : (range.commonAncestorContainer.nodeType === 1 ? range.commonAncestorContainer.closest?.(selector) : null);
    if (!part || !part.closest('.sheet')) return null;
    const section = part.closest('[data-source-block]');
    if (!section) return null;
    const offsets = rangeOffsets(part, range);
    if (!offsets) return null;
    const text = plainText(part).slice(offsets.start, offsets.end);
    if (!text.trim()) return null;
    return {
      blockId: section.dataset.sourceBlock,
      part: part.classList.contains('translation') ? 'translation' : 'original',
      start: offsets.start, end: offsets.end, text, rect: range.getBoundingClientRect(),
    };
  }

  function onSelectionEnd(event) {
    if (searchSelecting || event.target.closest?.('.popover, input, textarea, select')) return;
    setTimeout(() => {
      const picked = readSelection();
      if (!picked) { selectionPop.hidden = true; return; }
      pendingSelection = picked;
      markPop.hidden = true;
      place(selectionPop, picked.rect);
    }, 0);
  }
  reading.addEventListener('mouseup', onSelectionEnd);
  reading.addEventListener('keyup', event => { if (event.shiftKey) onSelectionEnd(event); });
  reading.addEventListener('touchend', onSelectionEnd);

  selectionPop.addEventListener('mousedown', event => event.preventDefault());
  selectionPop.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button || !pendingSelection) return;
    const { rect, ...picked } = pendingSelection;
    if (button.dataset.hlColor) {
      highlights.add(picked, button.dataset.hlColor);
    } else if (button.dataset.selAction === 'copy') {
      copyText(`“${picked.text.trim()}”\n—— ${citeShort(picked.blockId)}`, L('已复制，末尾带着出处', 'Quote copied, with its source'));
    } else if (button.dataset.selAction === 'translate') {
      document.dispatchEvent(new CustomEvent('reader:translate', {detail: picked}));
    } else if (button.dataset.selAction === 'ask') {
      askAbout(picked);
    } else if (button.dataset.selAction === 'favorite') {
      document.dispatchEvent(new CustomEvent('reader:favorite-passage', { detail: picked }));
    } else {
      notes.startNote({ sourceId: picked.blockId, quote: picked, kind: button.dataset.selAction });
    }
    getSelection().removeAllRanges();
    hidePopovers();
  });

  reading.addEventListener('click', event => {
    const mark = event.target.closest('mark.hl');
    if (event.target.closest('.ref-marker')) return;
    if (!mark || !getSelection().isCollapsed) return;
    activeMark = mark.dataset.hl;
    selectionPop.hidden = true;
    place(markPop, mark.getBoundingClientRect());
  });
  markPop.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button || !activeMark) return;
    const item = highlights.list.find(entry => entry.id === activeMark);
    if (!item) return;
    if (button.dataset.markColor) highlights.recolor(item.id, button.dataset.markColor);
    else if (button.dataset.markAction === 'delete') highlights.remove(item.id);
    else if (button.dataset.markAction === 'ask') askAbout(item);
    else if (button.dataset.markAction === 'translate') document.dispatchEvent(new CustomEvent('reader:translate', {detail: item}));
    else if (button.dataset.markAction === 'favorite') document.dispatchEvent(new CustomEvent('reader:favorite-passage', { detail: item }));
    else notes.startNote({ sourceId: item.blockId, quote: item, existingHighlight: item.id });
    hidePopovers();
  });

  /* ------------------------------------------------------------ search */
  const search = (() => {
    const bar = $('#searchbar');
    const input = $('#search-input');
    const count = $('#search-count');
    const toggle = $('#search-toggle');
    const canHighlight = typeof CSS !== 'undefined' && 'highlights' in CSS && typeof Highlight === 'function';
    let hits = [];
    let current = -1;
    let timer = 0;

    function clear() {
      hits = [];
      current = -1;
      if (canHighlight) { CSS.highlights.delete('search-hit'); CSS.highlights.delete('search-current'); }
      count.textContent = '';
    }

    function run() {
      clear();
      const query = input.value.trim().toLowerCase();
      if (!query) return;
      const parts = $$('.sheet .original, .sheet .translation, .sheet .equation-row')
        .filter(element => element.offsetParent !== null || element.getClientRects().length);
      for (const element of parts) {
        const nodes = textNodes(element);
        const text = nodes.map(textNode => textNode.data).join('').toLowerCase();
        let at = text.indexOf(query);
        while (at !== -1) {
          const range = document.createRange();
          let total = 0;
          let started = false;
          for (const textNode of nodes) {
            const next = total + textNode.length;
            const visible = visibleNode(textNode);
            if (!started && at < next) {
              if (visible === textNode) range.setStart(textNode, at - total);
              else range.setStartBefore(visible);
              started = true;
            }
            if (started && at + query.length <= next) {
              if (visible === textNode) range.setEnd(textNode, at + query.length - total);
              else range.setEndAfter(visible);
              break;
            }
            total = next;
          }
          hits.push({ range, blockId: element.closest('[data-source-block]')?.dataset.sourceBlock });
          at = text.indexOf(query, at + query.length);
        }
      }
      if (canHighlight && hits.length) CSS.highlights.set('search-hit', new Highlight(...hits.map(hit => hit.range)));
      if (hits.length) move(0, true);
      else count.textContent = L('没找到', 'No match');
    }

    function move(delta, absolute = false) {
      if (!hits.length) return;
      current = absolute ? delta : (current + delta + hits.length) % hits.length;
      const hit = hits[current];
      count.textContent = `${current + 1} / ${hits.length}`;
      if (canHighlight) CSS.highlights.set('search-current', new Highlight(hit.range));
      else {
        searchSelecting = true;
        getSelection().removeAllRanges();
        getSelection().addRange(hit.range);
        setTimeout(() => { searchSelecting = false; }, 50);
      }
      const holder = hit.range.startContainer.nodeType === 1 ? hit.range.startContainer : hit.range.startContainer.parentElement;
      holder?.scrollIntoView({ block: 'center' });
      if (hit.blockId) markSelected(hit.blockId);
    }

    function open() {
      bar.hidden = false;
      toggle.setAttribute('aria-expanded', 'true');
      input.focus();
      input.select();
      if (input.value) run();
    }
    function close() {
      bar.hidden = true;
      toggle.setAttribute('aria-expanded', 'false');
      clear();
    }
    toggle.addEventListener('click', () => (bar.hidden ? open() : close()));
    $('#search-toggle-mobile')?.addEventListener('click', () => (bar.hidden ? open() : close()));
    input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 160); });
    input.addEventListener('keydown', event => {
      if (event.key === 'Enter') { event.preventDefault(); if (current === -1) run(); else move(event.shiftKey ? -1 : 1); }
      if (event.key === 'Escape') { event.preventDefault(); close(); }
    });
    $('#search-next').addEventListener('click', () => move(1));
    $('#search-prev').addEventListener('click', () => move(-1));
    $('#search-close').addEventListener('click', close);
    return { open, close, refresh() { if (!bar.hidden && input.value) run(); }, isOpen: () => !bar.hidden };
  })();

  /* ------------------------------------------------------------ notes and review */
  const notes = (() => {
    const container = $('#notes-workspace');
    const legacyKey = `${PREFIX}:${data.paperKey}:notes`;
    const maxLength = 20000;
    let list = [];
    let editing = null;
    let quote = null;
    let linkHighlight = null;
    let sourceTouched = false;
    let filter = 'all';
    let notice = null;

    const kinds = { note: ['笔记', 'Note'], review: ['审稿意见', 'Review comment'] };
    const kind = node('select', { id: 'note-type' });
    const source = node('select', { id: 'note-source' });
    const text = node('textarea', { id: 'note-text', rows: 4, maxLength, placeholder: '' });
    const quoteBox = node('div', { className: 'note-quote', hidden: true });
    const save = node('button', { type: 'submit', className: 'primary-button', id: 'note-save' });
    const cancel = node('button', { type: 'button', className: 'subtle-button', hidden: true }, uiSpan('取消', 'Cancel'));
    const exportJson = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('备份到文件', 'Back up to file'));
    const exportMd = node('button', { type: 'button', className: 'subtle-button', 'data-export-md': '' }, uiSpan('导出成 Markdown', 'Export as Markdown'));
    const importTrigger = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('从备份恢复', 'Restore from backup'));
    const importFile = node('input', { type: 'file', accept: 'application/json,.json', hidden: true });
    const status = node('p', { className: 'notes-status', role: 'status' });
    const filterBar = node('div', { className: 'note-filter' });
    const listEl = node('ul', { className: 'note-list' });
    const filters = [['all', '全部', 'All'], ['note', '笔记', 'Notes'], ['review', '审稿', 'Review'], ['highlight', '划线', 'Highlights'], ['here', '正在读的这段', 'This passage']];
    for (const [value, zh, en] of filters) {
      const button = node('button', { type: 'button', 'aria-pressed': String(value === filter) }, uiSpan(zh, en));
      button.dataset.filter = value;
      filterBar.append(button);
    }

    const field = (control, zh, en, className = '') => node('label', { className }, uiSpan(zh, en), control);
    const form = node('form', { className: 'note-form' },
      node('div', { className: 'note-fields' }, field(kind, '类型', 'Type'), field(source, '记在哪段', 'Passage')),
      quoteBox,
      field(text, '写点什么', 'Your note', 'note-body-field'),
      node('div', { className: 'note-actions' }, save, cancel));
    container.append(
      form, node('div', { className: 'notes-transfer' }, exportMd, exportJson, importTrigger, importFile), status, filterBar, listEl);

    function validNotes(value) {
      if (!Array.isArray(value)) throw new Error('Expected a list of notes');
      const seen = new Set();
      return value.map(entry => {
        const ok = typeof entry?.id === 'string' && /^[a-zA-Z0-9-]{1,90}$/.test(entry.id)
          && (entry.kind === 'note' || entry.kind === 'review')
          && (entry.sourceId === null || (typeof entry.sourceId === 'string' && /^[A-Za-z][A-Za-z0-9_-]*$/.test(entry.sourceId)))
          && typeof entry.text === 'string' && entry.text.trim() && entry.text.length <= maxLength;
        if (!ok || seen.has(entry.id)) throw new Error('Invalid note');
        seen.add(entry.id);
        const clean = { id: entry.id, kind: entry.kind, sourceId: entry.sourceId, text: entry.text };
        if (typeof entry.quote === 'string' && entry.quote.length <= 5000) clean.quote = entry.quote;
        if (typeof entry.highlight === 'string' && /^[A-Za-z0-9-]{1,90}$/.test(entry.highlight)) clean.highlight = entry.highlight;
        if (typeof entry.created === 'string' && entry.created.length <= 40) clean.created = entry.created;
        return clean;
      });
    }

    try { list = validNotes(store.get(legacyKey, [])); } catch { list = []; }
    const persist = () => store.set(legacyKey, list);

    function setNotice(zh, en) { notice = [zh, en]; refreshStatus(); }
    function refreshStatus() {
      const warning = storageAvailable ? '' : L('浏览器现在存不了记录。关掉页面前，先点「备份到文件」。', 'This browser can’t save right now. Choose “Back up to file” before closing.');
      status.textContent = [warning, notice && L(...notice)].filter(Boolean).join(' ');
    }

    function fillSources(selected) {
      source.replaceChildren(new Option(L('整篇论文', 'Whole paper'), ''), ...order.map(id => new Option(sourceLabel(id), id)));
      if (selected && !blocks.has(selected)) source.add(new Option(L(`原定位 ${selected}`, `Previous anchor ${selected}`), selected));
      source.value = selected || '';
    }
    function fillKinds(value) {
      kind.replaceChildren(...Object.entries(kinds).map(([key, words]) => new Option(L(...words), key)));
      kind.value = value || 'note';
    }
    function refreshEditor() {
      save.replaceChildren(editing ? uiSpan('保存修改', 'Save changes') : uiSpan('保存', 'Save'));
      cancel.hidden = !editing && !quote;
      text.placeholder = L('读到这里想到了什么？疑问、理解、审稿意见都可以。', 'What did this make you think? A question, an idea, a review comment…');
      quoteBox.hidden = !quote;
      if (quote) {
        const remove = node('button', { type: 'button', className: 'mini-button' }, uiSpan('不带这句', 'Remove quote'));
        remove.addEventListener('click', () => { quote = null; linkHighlight = null; refreshEditor(); });
        quoteBox.replaceChildren(remove, document.createTextNode(`“${quote.text.trim()}”`));
      }
    }

    function sortKey(sourceIdValue) { return sourceIdValue && orderIndex.has(sourceIdValue) ? orderIndex.get(sourceIdValue) : -1; }

    function entries() {
      const all = [
        ...list.map(note => ({ type: note.kind, note })),
        ...highlights.list.filter(item => !list.some(note => note.highlight === item.id)).map(item => ({ type: 'highlight', item })),
      ];
      const here = selectedBlock ?? spyBlock;
      return all.filter(entry => {
        const sourceIdValue = entry.note?.sourceId ?? entry.item?.blockId;
        if (filter === 'all') return true;
        if (filter === 'here') return sourceIdValue === here;
        return entry.type === filter;
      }).sort((a, b) => sortKey(a.note?.sourceId ?? a.item?.blockId) - sortKey(b.note?.sourceId ?? b.item?.blockId)
        || String(a.note?.created ?? a.item?.created ?? '').localeCompare(String(b.note?.created ?? b.item?.created ?? '')));
    }

    function render() {
      const total = list.length + highlights.list.filter(item => !list.some(note => note.highlight === item.id)).length;
      $('#notes-count').textContent = total ? String(total) : '';
      listEl.replaceChildren();
      const shown = entries();
      if (!shown.length) {
        listEl.append(node('li', { className: 'reader-empty' }, total ? uiSpan('这一类还没有记录。', 'Nothing here yet.') : uiSpan('还没有记录。在正文里选中一句话试试。', 'Nothing yet. Try selecting a sentence in the paper.')));
        return;
      }
      for (const entry of shown) {
        const sourceIdValue = entry.note?.sourceId ?? entry.item?.blockId ?? null;
        const created = entry.note?.created ?? entry.item?.created;
        const words = entry.type === 'highlight' ? ['划线', 'Highlight'] : kinds[entry.type];
        const header = node('div', { className: 'note-entry-header' }, node('span', { className: 'kind-tag', 'data-kind': entry.type }, uiSpan(...words)));
        if (sourceIdValue && blocks.has(sourceIdValue)) header.append(node('a', { className: 'note-source-link', href: `#source-${sourceIdValue}`, textContent: sourceLabel(sourceIdValue) }));
        else if (sourceIdValue) header.append(node('span', { textContent: L(`原定位 ${sourceIdValue}`, `Previous anchor ${sourceIdValue}`) }));
        if (created) header.append(node('time', { dateTime: created, textContent: created.slice(0, 16).replace('T', ' ') }));
        const actions = node('div', { className: 'note-entry-actions' });
        const item = node('li', { className: 'note-entry' }, header);
        if (entry.type === 'highlight') {
          item.append(node('blockquote', { textContent: entry.item.text }));
          const toNote = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('记笔记', 'Add note'));
          toNote.addEventListener('click', () => startNote({ sourceId: entry.item.blockId, quote: entry.item, existingHighlight: entry.item.id }));
          const remove = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('删除', 'Delete'));
          remove.addEventListener('click', () => highlights.remove(entry.item.id));
          actions.append(toNote, remove);
        } else {
          const note = entry.note;
          if (note.quote) item.append(node('blockquote', { textContent: note.quote }));
          item.append(node('p', { className: 'note-text', textContent: note.text }));
          const edit = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('编辑', 'Edit'));
          edit.addEventListener('click', () => beginEdit(note));
          const remove = node('button', { type: 'button', className: 'subtle-button' }, uiSpan('删除', 'Delete'));
          remove.addEventListener('click', () => removeNote(note.id));
          actions.append(edit, remove);
        }
        item.append(actions);
        listEl.append(item);
      }
    }

    function beginEdit(note) {
      editing = note.id;
      fillKinds(note.kind);
      fillSources(note.sourceId ?? '');
      quote = note.quote ? { text: note.quote } : null;
      linkHighlight = note.highlight ?? null;
      text.value = note.text;
      refreshEditor();
      text.focus();
    }

    function removeNote(id) {
      list = list.filter(note => note.id !== id);
      if (editing === id) clearEditor();
      persist();
      highlights.refreshLinks();
      render();
      setNotice('已删除。', 'Deleted.');
    }

    function clearEditor() {
      editing = null;
      quote = null;
      linkHighlight = null;
      sourceTouched = false;
      text.value = '';
      fillKinds(kind.value);
      fillSources(selectedBlock ?? '');
      refreshEditor();
    }

    function startNote({ sourceId: id = null, quote: picked = null, kind: type = 'note', existingHighlight = null } = {}) {
      selectTab('notes');
      if (focusToggle.getAttribute('aria-pressed') === 'true') setFocus(false);
      editing = null;
      fillKinds(type === 'review' ? 'review' : 'note');
      fillSources(id ?? '');
      sourceTouched = Boolean(id);
      quote = picked ? { ...picked } : null;
      linkHighlight = existingHighlight;
      refreshEditor();
      if (!isSplit()) form.scrollIntoView({ block: 'start' });
      text.focus({ preventScroll: isSplit() });
    }

    form.addEventListener('submit', event => {
      event.preventDefault();
      const message = text.value.trim();
      if (!message) { setNotice('先写点内容再保存。', 'Write something first.'); text.focus(); return; }
      let highlightId = linkHighlight;
      if (quote && !highlightId && quote.blockId && Number.isInteger(quote.start)) {
        highlightId = highlights.add({ blockId: quote.blockId, part: quote.part, start: quote.start, end: quote.end, text: quote.text }, 'yellow').id;
      }
      const previous = list.find(note => note.id === editing);
      const entry = {
        id: editing ?? newId('note'), kind: kind.value, sourceId: source.value || null, text: message,
        created: previous?.created ?? new Date().toISOString(),
      };
      if (quote?.text) entry.quote = quote.text.trim();
      if (highlightId) entry.highlight = highlightId;
      list = editing ? list.map(note => (note.id === editing ? entry : note)) : [...list, entry];
      persist();
      clearEditor();
      highlights.refreshLinks();
      render();
      setNotice(storageAvailable ? '已保存。' : '这次先记下了，但浏览器存不了，关页前请备份到文件。', storageAvailable ? 'Saved.' : 'Kept for this session only. Export a backup.');
    });
    cancel.addEventListener('click', () => clearEditor());
    source.addEventListener('change', () => { sourceTouched = true; });
    filterBar.addEventListener('click', event => {
      const button = event.target.closest('[data-filter]');
      if (!button) return;
      filter = button.dataset.filter;
      for (const other of filterBar.children) other.setAttribute('aria-pressed', String(other === button));
      render();
    });

    /* backups */
    exportJson.addEventListener('click', () => {
      const reviewDone = store.get(paperKey('reviews-done'), {});
      download('paper-notes.json', JSON.stringify({
        format: 'nature-browser-reader-notes', version: 2, paperKey: data.paperKey,
        notes: list, highlights: highlights.list, reviewDone,
      }, null, 2), 'application/json');
    });
    importTrigger.addEventListener('click', () => importFile.click());
    importFile.addEventListener('change', async () => {
      const file = importFile.files[0];
      importFile.value = '';
      if (!file) return;
      try {
        const backup = JSON.parse(await file.text());
        if (backup?.format !== 'nature-browser-reader-notes' || ![1, 2].includes(backup.version)) throw new Error('format');
        if (backup.paperKey !== data.paperKey) { setNotice('这份备份属于另一篇论文。', 'This backup belongs to a different paper.'); return; }
        const known = new Set(list.map(note => note.id));
        const added = validNotes(backup.notes ?? []).filter(note => !known.has(note.id));
        const knownMarks = new Set(highlights.list.map(item => item.id));
        const marks = (Array.isArray(backup.highlights) ? backup.highlights : []).filter(validHighlight).filter(item => !knownMarks.has(item.id));
        if (!added.length && !marks.length) { setNotice('这份备份里的内容都已经在了。', 'Everything in this backup is already here.'); return; }
        list = [...list, ...added];
        persist();
        for (const item of marks) { highlights.list.push(item); highlights.paint(item); }
        highlights.save();
        if (backup.reviewDone && typeof backup.reviewDone === 'object') {
          reviews.merge(backup.reviewDone);
        }
        highlights.refreshLinks();
        render();
        setNotice(`已导入 ${added.length} 条记录、${marks.length} 处划线。`, `Imported ${added.length} note(s) and ${marks.length} highlight(s).`);
      } catch {
        setNotice('读不了这个文件，请选导出时得到的 .json 备份。', 'Can’t read this file. Choose the .json backup you exported.');
      }
    });

    return {
      render, startNote,
      validNotes,
      merge(entries, marks) {
        const added = validNotes(entries).filter(n => !list.some(old => n.id === old.id));
        const fresh = marks.filter(validHighlight).filter(m => !highlights.list.some(old => m.id === old.id));
        if (added.length) { list.push(...added); persist(); }
        for (const m of fresh) { highlights.list.push(m); highlights.paint(m); }
        if (fresh.length) { highlights.save(); highlights.refreshLinks(); }
        if (added.length || fresh.length) render();
      },
      linked: id => list.some(note => note.highlight === id),
      followSelection(id) {
        if (!editing && !sourceTouched && !text.value.trim() && !quote && blocks.has(id)) source.value = id;
        if (filter === 'here') render();
      },
      refreshLanguage() { fillKinds(kind.value); fillSources(source.value); refreshEditor(); refreshStatus(); render(); },
      all: () => list,
    };
  })();

  function download(name, content, type) {
    const blob = new Blob([content], { type });
    const url = URL.createObjectURL(blob);
    const link = node('a', { href: url, download: name });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  /* ------------------------------------------------------------ prepared review points */
  const reviews = (() => {
    const key = paperKey('reviews-done');
    let done = store.get(key, {});
    if (!done || typeof done !== 'object') done = {};
    const boxes = $$('[data-review-done]');
    const progress = $('#review-progress');
    function paint() {
      for (const box of boxes) {
        box.checked = Boolean(done[box.dataset.reviewDone]);
        box.closest('.review-card').classList.toggle('is-done', box.checked);
      }
      const finished = boxes.filter(box => box.checked).length;
      progress.textContent = boxes.length ? L(`核对了 ${finished} / ${boxes.length}`, `${finished} of ${boxes.length} checked`) : '';
    }
    boxes.forEach(box => box.addEventListener('change', () => {
      if (box.checked) done[box.dataset.reviewDone] = true; else delete done[box.dataset.reviewDone];
      store.set(key, done);
      paint();
    }));
    return {
      paint,
      merge(other) {
        for (const [index, value] of Object.entries(other)) if (value === true && /^\d+$/.test(index)) done[index] = true;
        store.set(key, done);
        paint();
      },
      isDone: index => Boolean(done[index]),
    };
  })();

  /* ------------------------------------------------------------ Markdown export */
  function exportMarkdown() {
    const paper = data.paper;
    const pick = texts => (language === 'en' ? texts.en || texts.zh : texts.zh || texts.en);
    const where = id => (id && blocks.has(id) ? sourceLabel(id) : L('整篇论文', 'Whole paper'));
    const lines = [`# ${paperTitle()}`, ''];
    if (paper.title && paper.title_zh) lines.push(`> ${language === 'en' ? paper.title_zh : paper.title}`, '');
    lines.push(`- ${L('引用', 'Citation')}: ${citation('gb')}`);
    lines.push(`- ${L('导出时间', 'Exported')}: ${new Date().toLocaleString()}`, '');
    const all = notes.all();
    const sorted = [...all].sort((a, b) => (orderIndex.get(a.sourceId) ?? -1) - (orderIndex.get(b.sourceId) ?? -1));
    const section = (title, items) => {
      if (!items.length) return;
      lines.push(`## ${title}`, '');
      items.forEach((note, index) => {
        lines.push(`### ${index + 1}. ${where(note.sourceId)}`);
        if (note.quote) lines.push('', ...note.quote.split('\n').map(line => `> ${line}`));
        lines.push('', note.text, '');
      });
    };
    section(L('我的审稿意见', 'My review comments'), sorted.filter(note => note.kind === 'review'));
    if (data.reviews.length) {
      lines.push(`## ${L('审稿时可以核对的地方', 'Things to check when reviewing')}`, '');
      const names = { major: L('主要问题', 'Major'), minor: L('次要问题', 'Minor'), check: L('待核查', 'To verify') };
      data.reviews.forEach((item, index) => {
        const state = reviews.isDone(String(index + 1)) ? L('已处理', 'resolved') : L('未处理', 'open');
        lines.push(`- [${reviews.isDone(String(index + 1)) ? 'x' : ' '}] **${names[item.severity] ?? ''}** ${pick(item.title)}（${state}）`);
        lines.push(`  ${pick(item.body)}`);
        lines.push(`  ${L('出处', 'Source')}: ${item.sources.map(where).join('; ')}`);
      });
      lines.push('');
    }
    section(L('阅读笔记', 'Reading notes'), sorted.filter(note => note.kind === 'note'));
    const marks = highlights.list.filter(item => !all.some(note => note.highlight === item.id))
      .sort((a, b) => (orderIndex.get(a.blockId) ?? 0) - (orderIndex.get(b.blockId) ?? 0) || a.start - b.start);
    if (marks.length) {
      lines.push(`## ${L('划线摘录', 'Highlights')}`, '');
      marks.forEach(item => lines.push(`- “${item.text.trim()}” — ${where(item.blockId)}`));
      lines.push('');
    }
    const extra = { lines: [] };
    document.dispatchEvent(new CustomEvent('reader:export-markdown', { detail: extra }));
    lines.push(...extra.lines);
    if (!all.length && !marks.length && !data.reviews.length && !extra.lines.length) lines.push(L('（还没有记录）', '(Nothing yet)'));
    const safe = (paper.title || 'paper').replace(/[^A-Za-z0-9一-鿿]+/g, '-').slice(0, 60).replace(/^-|-$/g, '');
    download(`${safe || 'paper'}-notes.md`, lines.join('\n'), 'text/markdown');
  }
  document.addEventListener('click', event => { if (event.target.closest('[data-export-md]')) exportMarkdown(); });

  /* ------------------------------------------------------------ offline math */
  // Keep one exact source string for notes, search and chat. KaTeX's visual and
  // accessible representations both contain text and must not be copied twice.
  const mathTokens = /\x60{3}[\s\S]*?\x60{3}|\x60[^\x60\n]*\x60|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)|(?<!\\)\$\$([\s\S]+?)\$\$|(?<![\\$])\$((?:\\\$|[^$\n])+?)\$(?!\$)/g;

  function typeset(source, tex, display) {
    if (!window.katex || !tex.trim()) return null;
    const options = { displayMode: display, throwOnError: true, trust: false, maxExpand: 1000, maxSize: 30 };
    const draw = expression => {
      const target = node('span');
      window.katex.render(expression, target, options);
      return target;
    };
    const lines = node('span', { className: 'math-lines' });
    // A comma followed by an explicit wide space often separates two equations.
    // Allow the browser to wrap there, without splitting a matrix or a group.
    const clauses = display && !/\\begin\b/.test(tex) ? tex.split(/(?<=,)\s*\\q{1,2}uad\b\s*/) : [tex];
    try {
      if (clauses.length > 1) {
        try { lines.append(...clauses.map(draw)); }
        catch { lines.append(draw(tex)); }
      } else {
        lines.append(draw(tex));
      }
    } catch { return null; }
    return node('span', { className: display ? 'reader-math display' : 'reader-math' },
      node('span', { className: 'math-source', hidden: true }, source), lines);
  }

  function renderMathIn(element) {
    for (const text of textNodes(element)) {
      if (text.parentElement.closest('.reader-math, code, pre, textarea, script, style, svg')) continue;
      const pieces = [];
      let last = 0;
      for (const match of text.data.matchAll(mathTokens)) {
        const [raw, bracket, paren, double, single] = match;
        const tex = bracket ?? paren ?? double ?? single;
        if (!tex || (single && (/^\s|\s$/.test(single) || /^\d[\d,.]*\s+[A-Za-z]/.test(single)))) continue;
        const math = typeset(raw, tex, Boolean(bracket || double));
        if (!math) continue;
        pieces.push(text.data.slice(last, match.index), math);
        last = match.index + raw.length;
      }
      if (pieces.length) text.replaceWith(...pieces, text.data.slice(last));
    }
  }

  function renderMath() {
    for (const element of $$('.equation-tex[data-latex]')) {
      const raw = element.dataset.latex;
      const tex = raw.trim();
      const token = [...tex.matchAll(mathTokens)][0];
      const body = token?.[0] === tex ? token.slice(1).find(Boolean) : tex;
      const math = body && typeset(raw, body, true);
      if (math) $('code', element)?.replaceWith(math);
    }
    for (const part of $$('.sheet, #panel-overview, #panel-close, #panel-visuals')) renderMathIn(part);
  }

  /* ------------------------------------------------------------ keyboard */
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      if (!isSplit() && root.classList.contains('sheet-open') && !document.querySelector('dialog[open]')) closeSheet();
      hidePopovers();
      termTip.hidden = true;
      closeMenus();
      closeToc();
      if (search.isOpen()) search.close();
      return;
    }
    const target = event.target;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (target.closest?.('input, textarea, select, [contenteditable="true"]') || document.querySelector('dialog[open]')) return;
    const actions = {
      j: () => step(1), k: () => step(-1), '/': () => search.open(), t: () => openToc(!tocDrawer.classList.contains('open')),
      ...Object.fromEntries(tabs.map((tab, index) => [String(index + 1), () => selectTab(tab.dataset.panel)])),
      l: () => setLanguage({ bi: 'zh', zh: 'en', en: 'bi' }[language]),
      n: () => notes.startNote({ sourceId: selectedBlock ?? spyBlock }),
      f: () => keepAnchor(() => setFocus(!settings.focus)),
      '+': () => setFont(settings.fontSize + 1), '=': () => setFont(settings.fontSize + 1), '-': () => setFont(settings.fontSize - 1),
      '?': () => keysDialog.showModal(),
    };
    const action = actions[event.key.length === 1 ? event.key.toLowerCase() : event.key] ?? actions[event.key];
    if (!action) return;
    event.preventDefault();
    action();
  });

  /* ------------------------------------------------------------ shared API for reader_study.js */
  window.NatureReader = Object.freeze({
    data, blocks, order, orderIndex, sections, store, paperKey, node, uiSpan, L, sourceLabel, plainText, renderMathIn,
    selectTab, closeSheet, setFocus, goTo, showToast, copyText, download, citation, citeShort, askAbout, isSplit, agentHosted,
    language: () => language,
    currentBlock: () => selectedBlock ?? spyBlock,
    storageOk: () => storageAvailable,
    libraryNotes: {validate: notes.validNotes, validHighlight, merge: notes.merge},
  });

  /* ------------------------------------------------------------ start */
  const measureBar = () => root.style.setProperty('--bar-h', `${Math.round(topbar.getBoundingClientRect().height)}px`);
  measureBar();
  window.addEventListener('resize', measureBar);
  setTheme(settings.theme);
  root.style.setProperty('--reading-size', `${settings.fontSize}px`);
  $('#font-size-value').textContent = String(settings.fontSize);
  setSplit(settings.split);
  setFocus(Boolean(settings.focus) && isSplit());
  applyOptions();
  renderMath();
  highlights.load();
  setLanguage(settings.language || 'bi', false);
  showClose(closeIds[0], false);
  reviews.paint();
  notes.render();

  const initial = sourceId(location.hash);
  if (location.hash === '#quality') selectTab('quality');
  else if (initial) requestAnimationFrame(() => goTo(initial, { updateAddress: false }));
  else {
    const last = store.get(paperKey('position'), null);
    if (typeof last === 'string' && blocks.has(last) && orderIndex.get(last) > 1) {
      showToast(L(`上次读到 ${sourceLabel(last)}`, `Last time you stopped at ${sourceLabel(last)}`),
        { label: L('接着读', 'Continue'), run: () => goTo(last, { updateAddress: false }) }, 9000);
    }
  }
  const tables = $$('.source-block .word-table');
  if (tables.length) {
    const dialog = document.createElement('dialog');
    dialog.className = 'expanded-table';
    dialog.setAttribute('aria-label', L('放大表格', 'Expanded table'));
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = L('关闭', 'Close');
    close.onclick = () => dialog.close();
    dialog.append(close);
    document.body.append(dialog);
    dialog.addEventListener('close', () => dialog.replaceChildren(close));
    tables.forEach(table => {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'expand-table';
      button.textContent = L('放大表格', 'Expand table');
      button.onclick = () => {
        dialog.replaceChildren(close, table.cloneNode(true));
        dialog.showModal();
      };
      table.before(button);
    });
  }
  requestAnimationFrame(updateSpy);
})();
