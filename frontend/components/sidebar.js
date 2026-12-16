/**
 * sidebar.js — Navigation sidebar component.
 * Renders nav items, repo status, and file tree.
 */

function renderSidebar(state) {
  const repoReady = state.repoReady;
  const repoName  = state.repoName || 'No repo loaded';

  const navItems = [
    { id: 'ingest',    icon: '📤', label: 'Upload Repo'   },
    { id: 'chat',      icon: '💬', label: 'Chat',    disabled: !repoReady },
    { id: 'summaries', icon: '📋', label: 'Summaries', disabled: !repoReady },
    { id: 'analysis',  icon: '🔬', label: 'Analysis',  disabled: !repoReady },
  ];

  const files = state.files || [];

  return `
    <aside id="sidebar">

      <!-- Brand -->
      <div class="sidebar-brand">
        <div class="brand-icon">🔭</div>
        <div>
          <div class="brand-name">CodeAtlas</div>
          <div class="brand-version">v1.0 · RAG SYSTEM</div>
        </div>
      </div>

      <!-- Navigation -->
      <nav class="sidebar-nav">
        <div class="nav-section-label">Navigation</div>
        ${navItems.map(item => `
          <div
            class="nav-item ${item.disabled ? 'opacity-40 pointer-events-none' : ''} ${state.currentPage === item.id ? 'active' : ''}"
            id="nav-${item.id}"
            onclick="${item.disabled ? '' : `Router.go('${item.id}')`}"
            title="${item.disabled ? 'Ingest a repo first' : item.label}"
            style="${item.disabled ? 'opacity:0.35;cursor:not-allowed;' : 'cursor:pointer;'}"
          >
            <span class="nav-icon">${item.icon}</span>
            <span>${item.label}</span>
            ${item.id === 'chat' && state.messageCount > 0 ? `<span style="margin-left:auto;background:var(--gradient-brand);color:white;font-size:0.65rem;font-weight:700;padding:1px 8px;border-radius:999px;">${state.messageCount}</span>` : ''}
          </div>
        `).join('')}

        <!-- File tree -->
        ${repoReady && files.length > 0 ? `
          <div class="nav-section-label" style="margin-top:var(--sp-4)">Files (${files.length})</div>
          <div class="file-tree">
            ${files.slice(0, 40).map(f => {
              const icon = FILE_ICONS[f.language] || '📄';
              const shortName = f.path.split(/[\\/]/).pop();
              return `
                <div class="file-tree-item" title="${f.path}" onclick="Chat.askAboutFile('${escapeHtml(f.path)}')">
                  <span class="file-tree-icon">${icon}</span>
                  <span class="truncate">${shortName}</span>
                </div>
              `;
            }).join('')}
            ${files.length > 40 ? `<div class="text-muted text-xs" style="padding:4px 12px;">+${files.length - 40} more files</div>` : ''}
          </div>
        ` : ''}
      </nav>

      <!-- Repo Status -->
      <div class="sidebar-status">
        <div class="status-label">Repository</div>
        <div class="status-value">
          <span class="status-dot ${repoReady ? 'ready' : state.ingesting ? 'loading' : ''}"></span>
          <span class="truncate" title="${repoName}">${repoName}</span>
        </div>
        ${repoReady ? `
          <div style="margin-top:var(--sp-2);display:flex;gap:var(--sp-2);">
            <div style="flex:1;text-align:center;">
              <div style="font-size:1rem;font-weight:700;color:var(--clr-accent-1);">${state.totalFiles || 0}</div>
              <div class="text-xs text-muted">Files</div>
            </div>
            <div style="flex:1;text-align:center;">
              <div style="font-size:1rem;font-weight:700;color:var(--clr-accent-2);">${state.totalChunks || 0}</div>
              <div class="text-xs text-muted">Chunks</div>
            </div>
          </div>
        ` : ''}
      </div>

      <!-- Reset button -->
      ${repoReady ? `
        <div style="padding:var(--sp-3)">
          <button class="btn btn-danger w-full btn-sm" onclick="App.resetRepo()">
            🗑️ Reset Repository
          </button>
        </div>
      ` : ''}
    </aside>
  `;
}

const FILE_ICONS = {
  python:     '🐍',
  javascript: '🟨',
  typescript: '🔷',
  java:       '☕',
  go:         '🐹',
  rust:       '🦀',
  cpp:        '⚙️',
  c:          '🔵',
  c_sharp:    '💜',
  ruby:       '💎',
  php:        '🐘',
  kotlin:     '🎯',
  swift:      '🍎',
};

function escapeHtml(str) {
  return str.replace(/'/g, "\\'").replace(/"/g, '&quot;');
}
