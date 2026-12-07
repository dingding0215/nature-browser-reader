(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const paper = JSON.parse(byId('reader-data').textContent).paper;
  const session = document.querySelector('meta[name="reader-agent-session"]').content;
  const ready = Boolean(session) && location.protocol === 'http:' && location.hostname === '127.0.0.1';
  const form = byId('agent-form');
  const input = byId('agent-question');
  const send = byId('agent-send');
  const stop = byId('agent-stop');
  const log = byId('agent-log');
  const status = byId('agent-status');
  const quote = byId('agent-quote');
  const source = byId('agent-source');
  const turns = [];
  let attachment = null;
  let request = null;

  const language = () => document.documentElement.dataset.language === 'en' ? 'en' : 'zh';
  const tr = (zh, en) => language() === 'en' ? en : zh;
  const limit = (text, size) => Array.from(text.trim()).slice(0, size).join('');
  const errors = {
    input: ['问题或引用格式有误。', 'Check the question and its excerpt.'],
    origin: ['连接已失效，刷新本地阅读器后重试。', 'Reload the local reader and try again.'],
    busy: ['Codex 正在回答另一条问题，请稍后再试。', 'Codex is answering another question. Try again shortly.'],
    agent_start: ['本地 Codex 无法启动，请检查 Codex CLI。', 'Codex could not start. Check the local Codex CLI.'],
    agent_config: ['Codex 无法在独立的阅读会话中启动。', 'Codex could not start an isolated reading session.'],
    login: ['请先在终端运行 codex login。', 'Run codex login in a terminal, then try again.'],
    limit: ['Codex 暂时达到使用限额。', 'Codex has temporarily reached its usage limit.'],
    timeout: ['Codex 回复超时，可以重新发送。', 'The request timed out. You can send it again.'],
    network: ['本地 Agent 连接中断。确认服务仍在运行后重试。', 'The local connection was interrupted. Check the server and try again.'],
    other: ['Codex 没能完成这次回复，可以重新发送。', 'Codex could not finish this reply. You can send it again.'],
  };

  function state(message, failed = false) {
    status.textContent = message;
    status.dataset.error = String(failed);
  }

  function refreshSend() {
    send.disabled = !ready || Boolean(request) || !input.value.trim();
    stop.hidden = !request;
  }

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
    name.textContent = role === 'reader' ? tr('你', 'You') : 'Codex';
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

  byId('agent-detach').addEventListener('click', () => {
    attachment = null;
    quote.hidden = true;
    input.focus({ preventScroll: true });
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    const question = input.value.trim();
    if (!ready || request || !question) return;
    const excerpt = attachment;
    const lang = language();
    const title = lang === 'en' ? paper.title || paper.title_zh : paper.title_zh || paper.title;
    const payload = { language: lang, question, title: limit(title || document.title, 400), excerpt, history: turns.slice(-4) };
    const controller = new AbortController();
    request = controller;
    input.value = '';
    refreshSend();
    message('reader', question, excerpt);
    const reply = message('agent', '');
    let answer = '';
    state(tr('正在等 Codex 回复…', 'Waiting for Codex…'));
    log.scrollTop = log.scrollHeight;
    try {
      const response = await fetch('/api/ask', {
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
      turns.push({ question, answer: limit(answer, 2500) });
      state(tr('已回答，可以继续追问。', 'Reply complete. You can ask a follow-up.'));
    } catch (error) {
      if (controller.signal.aborted) {
        state(tr('已停止。', 'Stopped.'));
      } else {
        state(tr(...(errors[error.message] || (error instanceof TypeError ? errors.network : errors.other))), true);
      }
      if (!input.value.trim()) input.value = question;
      if (!answer) reply.parentElement.remove();
    } finally {
      request = null;
      refreshSend();
    }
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
  refreshSend();
})();
