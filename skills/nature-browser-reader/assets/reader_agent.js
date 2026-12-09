(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const paper = JSON.parse(byId('reader-data').textContent).paper;
  let session = document.querySelector('meta[name="reader-agent-session"]').content;
  let ready = Boolean(session) && location.protocol === 'http:' && location.hostname === '127.0.0.1';
  const form = byId('agent-form');
  const input = byId('agent-question');
  const send = byId('agent-send');
  const stop = byId('agent-stop');
  const log = byId('agent-log');
  const status = byId('agent-status');
  const quote = byId('agent-quote');
  const source = byId('agent-source');
  const models = JSON.parse(document.querySelector('meta[name="reader-models"]')?.content || '[]');
  const picker = byId('agent-model');
  const histories = new Map();
  const files = [];
  const upload = byId('agent-upload');
  const fileList = byId('agent-files');
  const add = byId('agent-add');
  const warning = document.createElement('div');
  warning.className = 'agent-warn';
  warning.setAttribute('role', 'status');
  fileList.after(warning);
  for (const model of models) picker.add(new Option(model.label, model.id));
  const selected = () => models.find(m => m.id === picker.value);
  let attachment = null;
  let request = null;

  const language = () => document.documentElement.dataset.language === 'en' ? 'en' : 'zh';
  const tr = (zh, en) => language() === 'en' ? en : zh;
  const limit = (text, size) => Array.from(text.trim()).slice(0, size).join('');
  const errors = {
    input: ['问题或附上的原文太长、格式不对，改短一点再发。', 'Check the question and its excerpt.'],
    origin: ['连接断了，刷新页面再试。', 'Reload the local reader and try again.'],
    busy: ['本地服务正在处理上一个请求，稍后再试。', 'The reader is busy. Please retry shortly.'],
    agent_start: ['本机的 Codex 没能启动，检查一下 Codex CLI 有没有装好。', 'Codex could not start. Check the local Codex CLI.'],
    agent_config: ['Codex 没能开一个单独的阅读会话，重启 serve_reader.py 再试。', 'Codex could not start an isolated reading session.'],
    login: ['请先在终端运行 codex login。', 'Run codex login in a terminal, then try again.'],
    limit: ['达到服务限额，请稍后再试。', 'Provider limit reached. Please retry later.'],
    provider: ['模型请求失败。请检查网络、模型名称和服务地址，或缩短附件。', 'Check the connection, model name, endpoint and context length.'],
    api_login: ['请检查服务端的 API 密钥和模型权限。', 'Check the API key and model permissions on the server.'],
    claude_cli: ['请检查 Claude Code 版本、登录状态和额度。', 'Check the Claude Code version, sign-in and quota.'],
    incomplete: ['回复中断或达到输出上限，请缩小问题范围后重试。', 'Reply interrupted or truncated. Try a shorter question.'],
    vision: ['当前模型设为纯文本。请换用看图模型，或移除图片并按文字读 PDF。', 'Choose a vision model or remove images and use PDF text.'],
    vision_request: ['模型未接受这次图片请求。请检查模型是否支持看图，或减少图片。', 'Image request rejected. Check vision support or send fewer images.'],
    file_type: ['暂不支持此格式，请展开格式说明。', 'Unsupported format. See the list below.'],
    file_size: ['单个文件最多 16 MiB，请压缩或分拆文件。', 'Split or compress this file. Limit: 16 MiB.'],
    image_size: ['每次最多 6 张图片，处理后合计不超过 12 MiB。', 'Send up to 6 images totaling 12 MiB after processing.'],
    file_count: ['每次最多 6 个文件。', 'Attach up to 6 files.'],
    text_size: ['附件合计超过 6 万字，请减少页数或在预览中删减文字。', 'Trim the previews or select fewer pages. Combined limit: 60,000 characters.'],
    bad_file: ['读取失败，请检查文件内容、格式和文件名。', 'Check the file contents, format and name.'],
    install_pdf: ['请在运行服务的 Python 环境安装 PyMuPDF（python -m pip install pymupdf）。', 'Install PyMuPDF in the server environment with python -m pip install pymupdf.'],
    pages: ['页码超出范围或格式不对，可填 1,3-5。', 'Check the page range, e.g. 1,3-5.'],
    page_limit: ['请选择页码。文字一次最多 200 页，图片最多 6 页。', 'Select up to 200 text pages or 6 image pages.'],
    locked: ['请先解锁这份 PDF。', 'Unlock this PDF first.'],
    scan: ['没有提取到文字。请选页并勾选「按图片读」，再点「读取」。', 'No text found. Select pages, enable page images and click Read.'],
    encoding: ['请另存为 UTF-8 文本后重试。', 'Save as UTF-8 text and retry.'],
    empty: ['附件没有可发送的内容，请补充或移除。', 'Empty attachment. Add content or remove it.'],
    pending: ['请先读取或移除未就绪的附件。', 'Read or remove pending files before sending.'],
    timeout: ['等太久没回复，可以再发一次。', 'The request timed out. You can send it again.'],
    network: ['和本地服务的连接断了。看看终端里的 serve_reader.py 还在不在运行。', 'The local connection was interrupted. Check the server and try again.'],
    other: ['这次没答完，可以再发一次。', 'Reply incomplete. Try again.'],
  };

  function state(message, failed = false) {
    const labels = Array.isArray(message) ? message : [message, message];
    status.dataset.zh = labels[0];
    status.dataset.en = labels[1];
    status.textContent = tr(...labels);
    status.dataset.error = String(failed);
  }

  function refreshSend() {
    const issue = fileIssue();
    warning.textContent = issue ? tr(...errors[issue]) : '';
    warning.hidden = !issue;
    send.disabled = !ready || !selected() || Boolean(request) || !input.value.trim() || Boolean(issue);
    add.disabled = !ready || Boolean(request) || files.length >= 6 || files.some(f => f.busy);
    picker.disabled = Boolean(request);
    byId('agent-clear').disabled = Boolean(request) || files.some(f => f.busy);
    fileList.querySelectorAll('input,textarea,button').forEach(el => { el.disabled = Boolean(request) || Boolean(el.closest('[aria-busy="true"]')); });
    stop.hidden = !request;
  }

  function node(tag, cls = '', text = '') {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function button(text, action) {
    const b = node('button', 'mini-button', text);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  }

  function fileIssue() {
    let chars = 0, bytes = 0, count = 0;
    for (const f of files) {
      if (f.busy || f.dirty || !f.result) return 'pending';
      const {text, images} = f.result;
      if (!text.trim() && !images.length) return 'empty';
      chars += Array.from(text).length;
      for (const image of images) {
        bytes += image.data.length / 4 * 3 - (image.data.match(/=*$/)[0].length);
        count++;
      }
    }
    if (count && !selected()?.vision) return 'vision';
    if (count > 6 || bytes > 12 * 1024 * 1024) return 'image_size';
    if (chars > 60000) return 'text_size';
    return '';
  }

  function preview(image, small = false) {
    const img = node('img', small ? 'agent-thumb' : '');
    img.alt = image.page ? 'p. ' + image.page : tr('附件预览', 'Attachment preview');
    img.src = 'data:' + image.type + ';base64,' + image.data;
    return img;
  }

  function renderFiles() {
    fileList.replaceChildren();
    for (const f of files) {
      const card = node('section', 'agent-file');
      card.setAttribute('aria-busy', String(f.busy));
      const row = node('div', 'agent-file-row');
      const r = f.result;
      if (r?.images.length) row.append(preview(r.images[0], true));
      const remove = button(tr('移除', 'Remove'), () => {
        files.splice(files.indexOf(f), 1);
        renderFiles();
      });
      remove.setAttribute('aria-label', remove.textContent + ' ' + f.file.name);
      row.append(node('strong', '', f.file.name), remove);
      card.append(row);
      if (/\.pdf$/i.test(f.file.name)) {
        const controls = node('div', 'agent-file-row');
        const pages = node('input', 'agent-pages');
        pages.value = f.pages;
        pages.placeholder = tr('全部页，或填 1,3-5', 'All pages or 1,3-5');
        pages.setAttribute('aria-label', tr('PDF 页码', 'PDF pages'));
        const check = node('input');
        check.type = 'checkbox';
        check.checked = f.asImages;
        const label = node('label');
        label.append(check, tr(' 按图片读', ' Page images'));
        const change = () => {
          f.pages = pages.value.trim();
          f.asImages = check.checked;
          f.dirty = true;
          card.querySelector('.agent-preview')?.remove();
          card.querySelector('.agent-warn')?.remove();
          refreshSend();
        };
        pages.oninput = check.onchange = change;
        pages.onkeydown = e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); readFile(f); } };
        controls.append(pages, label, button(tr('读取', 'Read'), () => readFile(f)));
        card.append(controls);
        if (r?.pageCount) card.append(node('small', '', tr('原件共 ', 'Total pages · ') + r.pageCount + tr(' 页', '')));
      }
      if (f.busy) card.append(node('span', '', tr('本机读取中…', 'Reading locally…')));
      else if (!f.dirty && f.error) card.append(node('div', 'agent-warn', tr(...(errors[f.error] || errors.bad_file))));
      else if (!f.dirty && r) {
        const wrap = node('div', 'agent-preview');
        if (r.truncated) wrap.append(node('div', 'agent-warn', tr('只提取了前 6 万字。请核对预览，或缩小范围。', 'Only the first 60,000 characters were extracted. Check the preview or narrow the range.')));
        if (r.emptyPages?.length) wrap.append(node('div', 'agent-warn', tr('以下页未读到文字，可改按图片读 · ', 'No text on these pages. Try page images · ') + r.emptyPages.join(', ')));
        const details = node('details');
        details.open = !!f.open;
        details.ontoggle = () => { f.open = details.open; };
        const summary = node('summary');
        details.append(summary);
        if (r.images.length) {
          summary.textContent = tr('查看将发送的图片 · ', 'Preview images · ') + r.images.length;
          for (const image of r.images) {
            if (image.page) details.append(node('small', '', 'p. ' + image.page));
            details.append(preview(image));
          }
        } else {
          const area = node('textarea');
          area.rows = 6;
          area.value = r.text;
          area.setAttribute('aria-label', tr('将发送的文字', 'Text to send'));
          const updateCount = () => {
            summary.textContent = tr('预览或删改文字 · ', 'Review or edit text · ') + Array.from(r.text).length + tr(' 字', ' characters');
          };
          area.oninput = () => { r.text = area.value; updateCount(); refreshSend(); };
          updateCount();
          details.append(area);
        }
        wrap.append(details);
        card.append(wrap);
      }
      fileList.append(card);
    }
    refreshSend();
  }

  function encode(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = () => reject(new Error('bad_file'));
      reader.readAsDataURL(blob);
    });
  }

  async function imageFile(file) {
    const bitmap = await createImageBitmap(file);
    try {
      const scale = Math.min(1, 2400 / Math.max(bitmap.width, bitmap.height));
      const canvas = node('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .94));
      return {text:'', images:[{type:blob.type, data:await encode(blob)}]};
    } finally { bitmap.close(); }
  }

  async function readFile(f) {
    if (f.busy || request) return;
    f.busy = true;
    f.dirty = false;
    f.error = '';
    f.result = null;
    renderFiles();
    try {
      if (!f.file.size || f.file.size > 16 * 1024 * 1024) throw new Error('file_size');
      if (/\.(png|jpe?g|webp)$/i.test(f.file.name) || /^image\/(png|jpeg|webp)$/.test(f.file.type)) {
        f.result = await imageFile(f.file);
      } else {
        const data = await encode(f.file);
        const response = await connectedFetch('/api/prepare', {
          method:'POST', headers:{'Content-Type':'application/json', 'X-Reader-Session':session},
          body:JSON.stringify({name:f.file.name, data, pages:f.pages, asImages:f.asImages})
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.code || 'bad_file');
        f.result = result;
      }
    } catch (error) {
      f.error = Object.hasOwn(errors, error.message) ? error.message : 'bad_file';
    } finally {
      f.busy = false;
      renderFiles();
    }
  }

  async function addFiles(items) {
    if (!ready || request || files.some(f => f.busy)) return;
    if (files.length + items.length > 6) return state(errors.file_count, true);
    state('');
    const incoming = Array.from(items, file => ({file, pages:'', asImages:false, busy:false, dirty:true}));
    files.push(...incoming);
    for (const f of incoming) if (files.includes(f)) await readFile(f);
  }

  add.onclick = () => upload.click();
  upload.onchange = () => { addFiles(Array.from(upload.files)); upload.value = ''; };
  form.addEventListener('paste', e => {
    if (e.clipboardData?.files.length) {
      e.preventDefault();
      addFiles(Array.from(e.clipboardData.files));
    }
  });
  form.addEventListener('dragover', e => {
    if (!e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    form.classList.add('is-dragging');
  });
  form.addEventListener('dragleave', () => form.classList.remove('is-dragging'));
  form.addEventListener('drop', e => {
    if (!e.dataTransfer.files.length) return;
    e.preventDefault();
    form.classList.remove('is-dragging');
    addFiles(Array.from(e.dataTransfer.files));
  });

  function sourceLink(id, text) {
    const link = document.createElement('a');
    link.href = `#source-${id}`;
    link.textContent = text;
    return link;
  }

  function message(role, text, excerpt) {
    const article = document.createElement('article');
    article.className = 'agent-message';
    article.dataset.role = role;
    const name = document.createElement('strong');
    name.textContent = role === 'reader' ? tr('你', 'You') : selected().label;
    const body = document.createElement('p');
    body.textContent = text;
    article.append(name, body);
    if (excerpt) {
      const link = sourceLink(excerpt.id, excerpt.id);
      link.className = 'agent-message-source';
      article.append(link);
    }
    log.append(article);
    return body;
  }

  function linkCitations(element, text) {
    let offset = 0;
    const content = document.createDocumentFragment();
    for (const match of text.matchAll(/\[([A-Za-z][A-Za-z0-9_-]{0,63})\]/g)) {
      const id = match[1];
      if (!byId(`source-${id}`)) continue;
      content.append(text.slice(offset, match.index), sourceLink(id, match[0]));
      offset = match.index + match[0].length;
    }
    content.append(text.slice(offset));
    element.replaceChildren(content);
  }

  async function readReply(response, onDelta) {
    if (!response.ok) {
      const info = await response.json().catch(() => ({}));
      throw new Error(info.code || 'network');
    }
    if (!response.body || !response.headers.get('Content-Type')?.includes('application/x-ndjson')) {
      throw new Error('network');
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let pending = '';
    let completed = false;
    try {
      while (!completed) {
        const chunk = await reader.read();
        pending += decoder.decode(chunk.value, { stream: !chunk.done });
        const lines = pending.split('\n');
        pending = lines.pop();
        for (const line of lines) {
          if (!line.trim()) continue;
          const item = JSON.parse(line);
          if (item.type === 'error') throw new Error(item.code);
          if (item.type === 'delta') onDelta(item.text);
          if (item.type === 'done') completed = true;
        }
        if (chunk.done) break;
      }
      if (!completed) throw new Error('network');
    } finally {
      await reader.cancel().catch(() => {});
    }
  }

  // Translation has its own request, provider choice and display. Never reuse a chat turn.
  const dialog = byId('translate-dialog');
  const target = byId('translate-target');
  const translator = byId('translate-model');
  const run = byId('translate-run');
  const cancel = byId('translate-stop');
  const copy = byId('translate-copy');
  const result = byId('translate-result');
  const notice = byId('translate-status');
  const providers = JSON.parse(document.querySelector('meta[name="reader-translators"]')?.content || '[]');
  for (const m of providers) translator.add(new Option(m.label, m.id));
  let translating = null, approved = '', passage = '', translated = '';

  function resetTranslation() {
    translating?.abort();
    translating = null;
    target.disabled = translator.disabled = run.disabled = false;
    cancel.hidden = copy.hidden = true;
    notice.textContent = result.textContent = translated = '';
  }

  async function translate() {
    resetTranslation();
    if (Array.from(passage).length > 6000) {
      notice.textContent = tr('选文超过 6000 字符，请分段选择。', 'Select up to 6,000 characters at a time.');
      return;
    }
    const controller = new AbortController();
    translating = controller;
    approved = translator.value;
    target.disabled = translator.disabled = run.disabled = true;
    cancel.hidden = false;
    notice.textContent = tr('翻译中…', 'Translating…');
    let answer = '';
    try {
      const response = await connectedFetch('/api/translate', {
        method: 'POST', signal: controller.signal,
        headers: {'Content-Type': 'application/json', 'X-Reader-Session': session},
        body: JSON.stringify({model: approved, target: target.value, text: passage}),
      });
      await readReply(response, chunk => {
        if (translating === controller) result.textContent = (answer += chunk);
      });
      if (translating !== controller) return;
      if (!answer.trim()) throw new Error('other');
      translated = answer.trim();
      window.NatureReader.renderMathIn(result);
      copy.hidden = false;
      notice.textContent = tr('选文译文', 'Translation');
    } catch (error) {
      if (translating !== controller) return;
      result.textContent = '';
      notice.textContent = tr(...(errors[error.message] || (error instanceof TypeError ? errors.network : errors.other)));
    } finally {
      if (translating === controller) {
        translating = null;
        target.disabled = translator.disabled = run.disabled = false;
        cancel.hidden = true;
      }
    }
  }

  run.addEventListener('click', translate);
  target.addEventListener('change', resetTranslation);
  translator.addEventListener('change', () => { approved = ''; resetTranslation(); });
  cancel.addEventListener('click', () => { resetTranslation(); notice.textContent = tr('已停止。', 'Stopped.'); });
  copy.addEventListener('click', () => window.NatureReader.copyText(translated, tr('已复制译文', 'Translation copied')));
  dialog.addEventListener('close', resetTranslation);
  document.addEventListener('reader:translate', ({detail}) => {
    resetTranslation();
    passage = detail.text.trim();
    byId('translate-from').textContent = passage;
    const zh = /\p{Script=Han}/u.test(passage);
    target.value = zh ? 'en' : 'zh';
    const online = ready && providers.length > 0;
    byId('translate-controls').hidden = !online;
    const hint = byId('translate-hint');
    if (online) {
      hint.textContent = tr('只发送选中文字。确认一次后，本页再点「翻译」会直接使用此模型。可改选模型或译入语言。',
                            'Only selected text is sent. After confirmation, Translate reuses this model on this page. You can change the model or target.');
      if (approved === translator.value) translate();
    } else {
      hint.textContent = tr('逐句翻译需要配置模型并用新版 serve_reader.py 启动，不加 --library-only。离线时可查看已有的整段对照。',
                            'For fresh translations, configure a model and run the updated serve_reader.py without --library-only. Offline mode shows existing parallel passages.');
      const section = byId('block-' + detail.blockId);
      const other = section?.querySelector(detail.part === 'translation' ? '.original' : '.translation');
      if (other && section.querySelector('.translation') && section.querySelector('.original')) {
        translated = window.NatureReader.plainText(other).trim();
        notice.textContent = tr('已有整段对照（范围可能大于选文）', 'Existing parallel passage (may cover more than the selection)');
        result.textContent = translated;
        window.NatureReader.renderMathIn(result);
        copy.hidden = !translated;
      } else {
        notice.textContent = tr('这段没有预存对照。', 'No parallel text is stored for this passage.');
      }
    }
    dialog.showModal();
  });
  document.addEventListener('reader:attach-passage', event => {
    const { blockId, text } = event.detail;
    if (!text.trim() || !byId(`source-${blockId}`)) return;
    attachment = { id: blockId, text: limit(text, 2400) };
    source.href = `#source-${blockId}`;
    source.textContent = blockId;
    byId('agent-excerpt').textContent = attachment.text;
    quote.hidden = false;
    input.focus({ preventScroll: true });
  });

  document.addEventListener('reader:prefill-question', event => {
    const text = typeof event.detail?.question === 'string' ? event.detail.question : '';
    if (!text) return;
    input.value = limit(text, 1800);
    refreshSend();
    input.focus({ preventScroll: true });
    input.setSelectionRange(input.value.length, input.value.length);
  });

  byId('agent-detach').addEventListener('click', () => {
    attachment = null;
    quote.hidden = true;
    input.focus({ preventScroll: true });
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const question = input.value.trim();
    if (send.disabled || !question) return;
    const excerpt = attachment;
    const lang = language();
    const title = lang === 'en' ? paper.title || paper.title_zh : paper.title_zh || paper.title;
    const model = picker.value;
    const turns = histories.get(model) || [];
    histories.set(model, turns);
    const attachments = files.map(f => ({name:f.file.name, text:f.result.text, images:f.result.images}));
    const payload = { model, attachments, language: lang, question, title: limit(title || document.title, 400), excerpt, history: turns.slice(-4) };
    const controller = new AbortController();
    request = controller;
    input.value = '';
    refreshSend();
    const sent = message('reader', question, excerpt);
    for (const f of files) sent.parentElement.append(node('small', 'agent-file-note', f.file.name + (f.pages ? ' · p. ' + f.pages : '')));
    const reply = message('agent', '');
    let answer = '';
    state(['等待回复…', 'Waiting for a reply…']);
    log.scrollTop = log.scrollHeight;
    try {
      const response = await connectedFetch('/api/ask', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Reader-Session': session },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      await readReply(response, text => {
        answer += text;
        reply.textContent = answer;
        log.scrollTop = log.scrollHeight;
      });
      linkCitations(reply, answer);
      window.NatureReader.renderMathIn(reply);
      turns.push({ question, answer: limit(answer, 2500) });
      if (turns.length > 4) turns.shift();
      state(['答完了，可以接着问。', 'Reply complete. You can ask a follow-up.']);
    } catch (error) {
      if (controller.signal.aborted) {
        state(['已停止。', 'Stopped.']);
      } else {
        state(errors[error.message] || (error instanceof TypeError ? errors.network : errors.other), true);
      }
      if (!input.value.trim()) input.value = question;
      if (!answer) reply.parentElement.remove();
    } finally {
      request = null;
      refreshSend();
    }
  });

  picker.addEventListener('change', () => { state(['仅带上此模型的历史对话。请核对下方附件。', 'Only this model’s history will be sent. Check the attached files.']); refreshSend(); });
  byId('agent-clear').addEventListener('click', () => {
    histories.clear();
    log.replaceChildren();
    files.length = 0;
    byId('agent-detach').click();
    renderFiles();
    state(['已清空本页对话和附件。', 'Chat and attachments cleared from this page.']);
  });
  input.addEventListener('input', refreshSend);
  input.addEventListener('keydown', event => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing && !send.disabled) {
      event.preventDefault();
      form.requestSubmit(send);
    }
  });
  stop.addEventListener('click', () => request?.abort());
  byId('agent-offline').hidden = ready;
  byId('agent-online').hidden = !ready;
  function localize() {
    input.placeholder = tr('比如，附件里的图和这一段结论一致吗？', 'Does the attached figure support this passage?');
    status.textContent = status.dataset[language()] || '';
    log.querySelectorAll('[data-role="reader"] strong').forEach(el => { el.textContent = tr('你', 'You'); });
    renderFiles();
  }
  if (ready && !models.length) state(['当前仅启用本机文献库。需要问答时，请配置模型并重新启动服务。', 'Local library only. Configure a model and restart to enable questions.'], true);
  // Refresh capabilities without discarding notes, attachments or drafts.
  const loopback = location.protocol === 'http:' && location.hostname === '127.0.0.1';
  function replaceOptions(list, next, control) {
    if (JSON.stringify(list) === JSON.stringify(next)) return;
    const previous = control.value;
    list.splice(0,list.length,...next);
    control.replaceChildren(...next.map(m=>new Option(m.label,m.id)));
    if (next.some(m=>m.id===previous)) control.value=previous;
    else if(previous) control.selectedIndex=-1;
  }
  async function reconnect() {
    if (!loopback) return false;
    const response = await fetch('/api/session',{headers:{'X-Reader-Probe':'1'},cache:'no-store',redirect:'error',signal:AbortSignal.timeout(4000)});
    if (!response.ok) return false;
    const info = await response.json();
    if (!info.session || !Array.isArray(info.models) || !Array.isArray(info.translators)) return false;
    const wasOffline = !ready || !providers.length;
    session=info.session;
    ready=true;
    replaceOptions(models,info.models,picker);
    replaceOptions(providers,info.translators,translator);
    byId('agent-offline').hidden=true;
    byId('agent-online').hidden=false;
    if (wasOffline && providers.length && dialog.open) {
      byId('translate-controls').hidden=false;
      byId('translate-hint').textContent=tr('已连接，请确认译入语言和模型。','Connected. Check the language and model.');
      notice.textContent='';
    }
    if (wasOffline && models.length) state(['已连接阅读服务。','Reader connected.'],false);
    refreshSend();
    return true;
  }
  async function connectedFetch(url,options) {
    const sendOnce=()=>fetch(url,{...options,headers:{...options.headers,'X-Reader-Session':session}});
    const response=await sendOnce();
    // Only retry a rejected session. Never repeat an accepted model request.
    if(response.status===403 && await reconnect()) return sendOnce();
    return response;
  }
  if(loopback){
    const probe=()=>reconnect().catch(()=>false);
    window.addEventListener('pageshow',probe);
    window.addEventListener('focus',probe);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)probe()});
    setInterval(()=>{if(!document.hidden && (!ready || !models.length || !providers.length))probe()},8000);
    probe();
  }

  document.addEventListener('reader:language', localize);
  localize();
})();
