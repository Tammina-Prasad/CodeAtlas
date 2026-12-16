/**
 * chat.js — ChatGPT-style chat interface component.
 */

// -----------------------------------------------------------------------
// State
// -----------------------------------------------------------------------
const Chat = {
  messages: [],       // { role, content, refs, intent, confidence }
  isLoading: false,

  // ---- Rendering -------------------------------------------------------

  renderPage() {
    return `
      <div id="chat-page">
        <div class="chat-header">
          <div class="chat-header-title">💬 Codebase Chat</div>
          <div class="chat-header-meta">
            <span id="chat-intent-badge" class="intent-badge hidden"></span>
            <span id="chat-conf-badge" class="confidence-badge hidden"></span>
            <button class="btn btn-ghost btn-sm" onclick="Chat.clearHistory()" ${this.isLoading ? 'disabled' : ''}>Clear</button>
          </div>
        </div>

        <div id="messages-container">
          ${this.messages.length === 0 ? this._renderEmptyState() : this.messages.map(m => this._renderMessage(m)).join('')}
        </div>

        <div class="chat-input-area">
          <div class="chat-input-wrapper">
            <textarea
              id="chat-textarea"
              placeholder="Ask about the codebase… e.g. 'How does authentication work?'"
              rows="1"
              ${this.isLoading ? 'disabled' : ''}
              onkeydown="Chat.handleKey(event)"
              oninput="Chat.autoResize(this)"
            ></textarea>
            <button class="chat-send-btn" id="send-btn" ${this.isLoading ? 'disabled' : ''} onclick="Chat.send()" title="Send (Enter)">
              ➤
            </button>
          </div>
          <div class="chat-input-hint">
            <span>Press <kbd style="background:var(--clr-bg-elevated);padding:1px 6px;border-radius:4px;border:1px solid var(--clr-border);font-size:0.65rem;">Enter</kbd> to send · <kbd style="background:var(--clr-bg-elevated);padding:1px 6px;border-radius:4px;border:1px solid var(--clr-border);font-size:0.65rem;">Shift+Enter</kbd> for newline</span>
            <span id="token-hint" style="color:var(--clr-text-muted);"></span>
          </div>
        </div>
      </div>
    `;
  },

  _renderEmptyState() {
    const samples = [
      'How does authentication work?',
      'What does the main entry point do?',
      'Explain the database models',
      'Are there any potential bugs?',
      'How are API routes structured?',
      'What design patterns are used?',
    ];
    return `
      <div class="chat-empty-state">
        <div class="chat-empty-icon">🔭</div>
        <div style="font-size:1.1rem;font-weight:600;">Ask anything about the codebase</div>
        <div class="text-muted text-sm">The AI will search across all files and cite exact references</div>
        <div class="sample-questions">
          ${samples.map(q => `
            <div class="sample-q" onclick="Chat.quickAsk('${q.replace(/'/g, "&apos;")}')">${q}</div>
          `).join('')}
        </div>
      </div>
    `;
  },

  _renderMessage(msg) {
    const isUser = msg.role === 'user';
    const avatarEmoji = isUser ? '👤' : '🤖';

    let bubbleContent = '';
    if (isUser) {
      bubbleContent = `<div style="white-space:pre-wrap;">${escapeHtmlContent(msg.content)}</div>`;
    } else {
      // Render markdown
      const md = typeof marked !== 'undefined' ? marked.parse(msg.content) : escapeHtmlContent(msg.content);
      bubbleContent = md;
    }

    const refsHtml = !isUser && msg.refs && msg.refs.length > 0
      ? this._renderRefs(msg.refs)
      : '';

    return `
      <div class="message-row ${isUser ? 'user' : 'assistant'}" id="msg-${msg.id}">
        <div class="message-avatar">${avatarEmoji}</div>
        <div class="message-content-wrap">
          <div class="message-bubble">
            ${bubbleContent}
          </div>
          ${refsHtml}
        </div>
      </div>
    `;
  },

  _renderRefs(refs) {
    if (!refs || refs.length === 0) return '';
    const refId = 'refs-' + Math.random().toString(36).slice(2, 8);

    const refCards = refs.slice(0, 8).map(r => {
      const fileName = r.file.split(/[\\/]/).slice(-2).join('/');
      const langIcon = FILE_ICONS[r.language] || '📄';
      const scoreColor = r.similarity_score > 0.8 ? 'var(--clr-success)' :
                         r.similarity_score > 0.6 ? 'var(--clr-warning)' : 'var(--clr-text-muted)';
      return `
        <div class="ref-card">
          <div class="ref-header">
            <span style="font-size:1rem;">${langIcon}</span>
            <span class="ref-file">${fileName}</span>
            <span class="ref-lines">lines ${r.start_line}–${r.end_line}</span>
            <span class="ref-type-badge">${r.chunk_type}</span>
            <span class="ref-score" style="color:${scoreColor};">${Math.round(r.similarity_score * 100)}%</span>
          </div>
          <div style="font-size:0.75rem;color:var(--clr-text-muted);margin-bottom:6px;">
            <strong style="color:var(--clr-text-secondary);">${r.name}</strong>
          </div>
          ${r.snippet ? `<pre class="ref-snippet"><code>${escapeHtmlContent(r.snippet)}</code></pre>` : ''}
        </div>
      `;
    }).join('');

    return `
      <button class="refs-toggle-btn" onclick="Chat.toggleRefs('${refId}')">
        📌 <span>${refs.length} code reference${refs.length > 1 ? 's' : ''}</span>
        <span id="${refId}-arrow">▼</span>
      </button>
      <div class="refs-panel" id="${refId}">
        ${refCards}
      </div>
    `;
  },

  // ---- Actions ---------------------------------------------------------

  toggleRefs(refId) {
    const panel = document.getElementById(refId);
    const arrow = document.getElementById(refId + '-arrow');
    if (!panel) return;
    const isOpen = panel.classList.toggle('open');
    if (arrow) arrow.textContent = isOpen ? '▲' : '▼';
  },

  handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      this.send();
    }
  },

  autoResize(el) {
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 160) + 'px';
  },

  async quickAsk(text) {
    if (this.isLoading) return;
    const ta = document.getElementById('chat-textarea');
    if (ta) {
      ta.value = text;
      this.autoResize(ta);
    }
    await this.send();
  },

  askAboutFile(filePath) {
    Router.go('chat');
    setTimeout(() => {
      const ta = document.getElementById('chat-textarea');
      if (ta) {
        ta.value = `Explain what the file "${filePath}" does and its role in the codebase.`;
        this.autoResize(ta);
        ta.focus();
      }
    }, 100);
  },

  async send() {
    if (this.isLoading) return;

    const ta = document.getElementById('chat-textarea');
    const query = ta ? ta.value.trim() : '';
    if (!query) return;

    // Clear input
    ta.value = '';
    ta.style.height = 'auto';

    // Add user message
    const userMsg = { id: Date.now(), role: 'user', content: query };
    this.messages.push(userMsg);
    this._appendMessage(userMsg);

    // Show typing indicator
    this._showTyping();

    // Send to API
    this.isLoading = true;
    this._setInputEnabled(false);

    try {
      const history = this.messages
        .filter(m => m.role !== 'typing')
        .slice(-12)
        .map(m => ({ role: m.role, content: m.content }));

      const data = await API.post('/api/chat', {
        query,
        history: history.slice(0, -1),   // exclude the one we just added
        session_id: AppState.sessionId,
      });

      this._removeTyping();

      const assistantMsg = {
        id: Date.now() + 1,
        role: 'assistant',
        content: data.answer,
        refs: data.references,
        intent: data.intent,
        confidence: data.confidence,
        tokens: data.tokens_used,
      };
      this.messages.push(assistantMsg);
      this._appendMessage(assistantMsg);

      // Update header badges
      this._updateBadges(data.intent, data.confidence);

      // Update sidebar message count
      AppState.messageCount = this.messages.filter(m => m.role === 'user').length;
      App.refreshSidebar();

      // Re-run highlight.js on new code blocks
      setTimeout(() => {
        document.querySelectorAll('#messages-container pre code').forEach(el => {
          if (typeof hljs !== 'undefined') hljs.highlightElement(el);
        });
      }, 50);

    } catch (err) {
      this._removeTyping();
      const errMsg = {
        id: Date.now() + 1,
        role: 'assistant',
        content: `❌ **Error:** ${err.message || 'Request failed. Check your API key and try again.'}`,
        refs: [],
      };
      this.messages.push(errMsg);
      this._appendMessage(errMsg);
    }

    this.isLoading = false;
    this._setInputEnabled(true);
    if (ta && ta.isConnected) ta.focus();
  },

  clearHistory() {
    if (this.isLoading) return;
    AppState.sessionId = 'session-' + crypto.randomUUID();
    for (const id of ['chat-intent-badge', 'chat-conf-badge']) {
      document.getElementById(id)?.classList.add('hidden');
    }
    this.messages = [];
    AppState.messageCount = 0;
    App.refreshSidebar();
    const container = document.getElementById('messages-container');
    if (container) container.innerHTML = this._renderEmptyState();
  },

  // ---- DOM helpers -----------------------------------------------------

  _appendMessage(msg) {
    const container = document.getElementById('messages-container');
    if (!container) return;

    // Remove empty state if present
    const emptyState = container.querySelector('.chat-empty-state');
    if (emptyState) emptyState.remove();

    const div = document.createElement('div');
    div.innerHTML = this._renderMessage(msg);
    const el = div.firstElementChild;
    container.appendChild(el);

    // Scroll to bottom
    container.scrollTop = container.scrollHeight;

    // Highlight code
    if (typeof hljs !== 'undefined') {
      el.querySelectorAll('pre code').forEach(b => hljs.highlightElement(b));
    }
  },

  _showTyping() {
    const container = document.getElementById('messages-container');
    if (!container) return;
    const div = document.createElement('div');
    div.className = 'message-row assistant';
    div.id = 'typing-row';
    div.innerHTML = `
      <div class="message-avatar">🤖</div>
      <div class="message-content-wrap">
        <div class="typing-indicator">
          <div class="typing-dot"></div>
          <div class="typing-dot"></div>
          <div class="typing-dot"></div>
        </div>
      </div>
    `;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
  },

  _removeTyping() {
    const el = document.getElementById('typing-row');
    if (el) el.remove();
  },

  _setInputEnabled(enabled) {
    const ta  = document.getElementById('chat-textarea');
    const btn = document.getElementById('send-btn');
    if (ta)  ta.disabled  = !enabled;
    if (btn) btn.disabled = !enabled;
  },

  _updateBadges(intent, confidence) {
    const ib = document.getElementById('chat-intent-badge');
    const cb = document.getElementById('chat-conf-badge');
    if (ib) { ib.textContent = intent; ib.classList.remove('hidden'); }
    if (cb) {
      cb.textContent = `${Math.round(confidence * 100)}% confidence`;
      cb.classList.remove('hidden');
    }
  },
};

function escapeHtmlContent(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}
