/**
 * summaries.js — Repo + file summaries page and dependency/analysis page.
 */

const Summaries = {
  _repoSummary: null,
  _fileSummaries: {},
  _bugsData: null,
  _depsData: null,
  _activeTab: 'bugs',

  // -----------------------------------------------------------------------
  // Summaries page
  // -----------------------------------------------------------------------

  renderSummariesPage() {
    return `
      <div id="summaries-page">
        <div class="page-header" style="margin-bottom:var(--sp-6);">
          <h1 class="page-title">📋 Repository Summaries</h1>
          <p class="page-subtitle">AI-generated overviews of the codebase structure and individual files.</p>
        </div>

        <div id="repo-overview-section">
          <div style="display:flex;align-items:center;justify-content:center;padding:var(--sp-16);color:var(--clr-text-muted);">
            <span class="spinner"></span>&nbsp; Loading summary...
          </div>
        </div>

        <div style="margin-top:var(--sp-6);">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:var(--sp-4);">
            <h2 style="font-size:1.1rem;font-weight:700;">File Summaries</h2>
            <span class="text-muted text-sm" id="file-count-label"></span>
          </div>
          <div id="file-summaries-grid" class="file-summaries-grid">
            <div style="color:var(--clr-text-muted);font-size:0.85rem;">Loading files...</div>
          </div>
        </div>
      </div>
    `;
  },

  async loadSummaries() {
    await this._loadRepoSummary();
    await this._loadFileSummaries();
  },

  async _loadRepoSummary() {
    try {
      const data = await API.get('/api/summary');
      this._repoSummary = data;

      const section = document.getElementById('repo-overview-section');
      if (!section) return;

      const totalLang = Object.values(data.languages || {}).reduce((a, b) => a + b, 0) || 1;
      const langBars = Object.entries(data.languages || {})
        .sort(([, a], [, b]) => b - a)
        .slice(0, 8)
        .map(([lang, count]) => {
          const pct = Math.round((count / totalLang) * 100);
          const icon = FILE_ICONS[lang] || '📄';
          return `
            <div class="lang-row">
              <div class="lang-name">${icon} ${lang}</div>
              <div class="lang-bar-track">
                <div class="lang-bar-fill" style="width:${pct}%"></div>
              </div>
              <div class="lang-count">${count}</div>
            </div>
          `;
        }).join('');

      const chips = [
        `${data.total_files} files`,
        `${data.total_chunks} chunks`,
        ...Object.keys(data.languages || {}).slice(0, 3).map(l => l),
      ];

      section.innerHTML = `
        <div class="repo-overview-card">
          <div class="repo-overview-header">
            <div class="repo-icon">📦</div>
            <div>
              <div class="repo-name">${data.repo_name}</div>
              <div class="repo-meta-chips">
                ${chips.map(c => `<span class="chip">${c}</span>`).join('')}
              </div>
            </div>
          </div>
          <div class="repo-summary-text">${data.summary}</div>
          ${langBars ? `<div class="lang-bars" style="margin-top:var(--sp-5);">${langBars}</div>` : ''}
        </div>
      `;
    } catch (err) {
      const section = document.getElementById('repo-overview-section');
      if (section) section.innerHTML = `<div class="text-muted text-sm">Failed to load repo summary: ${err.message}</div>`;
    }
  },

  async _loadFileSummaries() {
    const grid = document.getElementById('file-summaries-grid');
    if (!grid) return;

    try {
      const filesData = await API.get('/api/files');
      const files = filesData.files || [];

      const label = document.getElementById('file-count-label');
      if (label) label.textContent = `${files.length} files indexed`;

      grid.innerHTML = files.slice(0, 30).map(f => {
        const fileName = f.path.split(/[\\/]/).pop();
        const icon = FILE_ICONS[f.language] || '📄';
        return `
          <div class="file-summary-card" onclick="Summaries.loadFileSummary('${escapeHtml(f.path)}', this)">
            <div class="file-summary-header">
              <span style="font-size:1.1rem;">${icon}</span>
              <span class="file-summary-name">${fileName}</span>
              <span class="chip">${f.language}</span>
              <span class="chip">${f.num_chunks} chunks</span>
            </div>
            <div class="file-summary-text" id="fsum-${encodeURIComponent(f.path)}">
              <span class="text-muted" style="cursor:pointer;">Click to generate summary ▸</span>
            </div>
          </div>
        `;
      }).join('');

    } catch (err) {
      grid.innerHTML = `<div class="text-muted">Failed to load files: ${err.message}</div>`;
    }
  },

  async loadFileSummary(filePath, cardEl) {
    const id = 'fsum-' + encodeURIComponent(filePath);
    const sumEl = document.getElementById(id);
    if (!sumEl) return;

    // Check cache
    if (this._fileSummaries[filePath]) {
      const cached = this._fileSummaries[filePath];
      sumEl.innerHTML = this._renderFileSumContent(cached);
      return;
    }

    sumEl.innerHTML = '<span class="spinner"></span> Generating summary...';

    try {
      const data = await API.post('/api/file-summary', { file_path: filePath });
      this._fileSummaries[filePath] = data;
      sumEl.innerHTML = this._renderFileSumContent(data);
    } catch (err) {
      sumEl.innerHTML = `<span class="text-muted">Error: ${err.message}</span>`;
    }
  },

  _renderFileSumContent(data) {
    const fns = data.functions?.slice(0, 6).join(', ') || '—';
    const cls = data.classes?.slice(0, 4).join(', ')   || '—';
    return `
      <div style="font-size:0.82rem;color:var(--clr-text-secondary);line-height:1.6;">${data.summary}</div>
      <div style="display:flex;gap:var(--sp-4);margin-top:var(--sp-3);font-size:0.72rem;color:var(--clr-text-muted);">
        <span>🔧 <strong>${fns}</strong></span>
        <span>📦 <strong>${cls}</strong></span>
        <span>📏 ${data.num_lines} lines</span>
      </div>
    `;
  },

  // -----------------------------------------------------------------------
  // Analysis page
  // -----------------------------------------------------------------------

  renderAnalysisPage() {
    return `
      <div id="analysis-page">
        <div class="page-header" style="margin-bottom:var(--sp-6);">
          <h1 class="page-title">🔬 Code Analysis</h1>
          <p class="page-subtitle">Static bug detection and dependency graph visualisation.</p>
        </div>

        <div class="analysis-tabs">
          <button class="analysis-tab active" id="tab-bugs" onclick="Summaries.switchTab('bugs')">🐛 Bug Detection</button>
          <button class="analysis-tab" id="tab-deps" onclick="Summaries.switchTab('deps')">🗺️ Dependencies</button>
        </div>

        <div id="analysis-content">
          <div style="display:flex;align-items:center;justify-content:center;padding:var(--sp-16);color:var(--clr-text-muted);">
            <span class="spinner"></span>&nbsp; Loading analysis...
          </div>
        </div>
      </div>
    `;
  },

  async loadAnalysis() {
    this._activeTab = 'bugs';
    await this._loadBugs();
  },

  async switchTab(tab) {
    this._activeTab = tab;
    // Update tab styles
    document.querySelectorAll('.analysis-tab').forEach(t => t.classList.remove('active'));
    const activeTab = document.getElementById('tab-' + tab);
    if (activeTab) activeTab.classList.add('active');

    if (tab === 'bugs') await this._loadBugs();
    else await this._loadDeps();
  },

  async _loadBugs() {
    const content = document.getElementById('analysis-content');
    if (!content) return;

    if (this._bugsData) {
      content.innerHTML = this._renderBugs(this._bugsData);
      return;
    }

    content.innerHTML = '<div style="display:flex;align-items:center;justify-content:center;padding:var(--sp-16);color:var(--clr-text-muted);"><span class="spinner"></span>&nbsp; Scanning for issues...</div>';

    try {
      const data = await API.get('/api/analyze/bugs');
      this._bugsData = data;
      content.innerHTML = this._renderBugs(data);
    } catch (err) {
      content.innerHTML = `<div class="text-muted">Failed to run bug detection: ${err.message}</div>`;
    }
  },

  _renderBugs(data) {
    const issues = data.issues || [];
    const errors   = issues.filter(i => i.severity === 'error');
    const warnings = issues.filter(i => i.severity === 'warning');
    const infos    = issues.filter(i => i.severity === 'info');

    const severityIcon = { error: '🔴', warning: '🟡', info: '🔵' };

    const summary = `
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:var(--sp-3);margin-bottom:var(--sp-5);">
        <div class="stat-card" style="border-color:hsl(355,85%,65%,0.3);">
          <div class="stat-value" style="color:var(--clr-error);">${errors.length}</div>
          <div class="stat-label">Errors</div>
        </div>
        <div class="stat-card" style="border-color:hsl(45,95%,58%,0.3);">
          <div class="stat-value" style="color:var(--clr-warning);">${warnings.length}</div>
          <div class="stat-label">Warnings</div>
        </div>
        <div class="stat-card" style="border-color:hsl(200,90%,60%,0.3);">
          <div class="stat-value" style="color:var(--clr-info);">${infos.length}</div>
          <div class="stat-label">Info</div>
        </div>
      </div>
    `;

    if (issues.length === 0) {
      return summary + '<div style="text-align:center;color:var(--clr-success);font-size:2rem;padding:var(--sp-8);">✅<br/><span style="font-size:1rem;display:block;margin-top:var(--sp-2);">No issues detected!</span></div>';
    }

    const cards = issues.map(issue => {
      const fileName = issue.file.split(/[\\/]/).slice(-2).join('/');
      return `
        <div class="bug-card">
          <div class="severity-icon severity-${issue.severity}">${severityIcon[issue.severity] || '⚪'}</div>
          <div class="bug-info">
            <div class="bug-category">${issue.category.replace(/_/g, ' ')}</div>
            <div class="bug-desc">${issue.description}</div>
            <div class="bug-file">📄 ${fileName} · line ${issue.line}</div>
            <div class="bug-suggestion">💡 ${issue.suggestion}</div>
          </div>
        </div>
      `;
    }).join('');

    return summary + cards;
  },

  async _loadDeps() {
    const content = document.getElementById('analysis-content');
    if (!content) return;

    content.innerHTML = `
      <div style="margin-bottom:var(--sp-4);">
        <div style="font-size:0.85rem;color:var(--clr-text-secondary);margin-bottom:var(--sp-3);">
          Import dependency graph — arrows show which files import which modules.
        </div>
        <div id="dep-graph"><canvas id="dep-canvas"></canvas></div>
        <div id="dep-legend" style="margin-top:var(--sp-3);font-size:0.72rem;color:var(--clr-text-muted);"></div>
      </div>
    `;

    if (this._depsData) {
      this._drawDeps(this._depsData);
      return;
    }

    try {
      const data = await API.get('/api/analyze/dependencies');
      this._depsData = data;
      this._drawDeps(data);
    } catch (err) {
      content.innerHTML = `<div class="text-muted">Failed to load dependencies: ${err.message}</div>`;
    }
  },

  _drawDeps(data) {
    const canvas = document.getElementById('dep-canvas');
    const legend = document.getElementById('dep-legend');
    if (!canvas) return;

    const edges = (data.edges || []).slice(0, 80);
    const nodes = data.nodes || [];

    if (nodes.length === 0) {
      canvas.parentElement.innerHTML = '<div style="padding:60px;text-align:center;color:var(--clr-text-muted);">No dependencies found.</div>';
      return;
    }

    const W = canvas.offsetWidth || 800;
    const H = canvas.offsetHeight || 450;
    canvas.width  = W;
    canvas.height = H;
    const ctx = canvas.getContext('2d');

    // Color palette for nodes
    const COLORS = ['#a78bfa','#60a5fa','#f472b6','#34d399','#fbbf24','#fb923c'];

    // Place nodes in a circle
    const nodeCount = Math.min(nodes.length, 40);
    const radius = Math.min(W, H) * 0.35;
    const cx = W / 2, cy = H / 2;

    const positions = {};
    nodes.slice(0, nodeCount).forEach((node, i) => {
      const angle = (i / nodeCount) * Math.PI * 2 - Math.PI / 2;
      positions[node] = {
        x: cx + radius * Math.cos(angle),
        y: cy + radius * Math.sin(angle),
        label: node.split(/[\\/]/).pop(),
        color: COLORS[i % COLORS.length],
      };
    });

    // Draw edges
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'hsl(265,85%,65%,0.25)';
    edges.forEach(e => {
      const src = positions[e.source];
      const tgt = positions[e.target];
      if (!src || !tgt) return;
      ctx.beginPath();
      ctx.moveTo(src.x, src.y);
      ctx.lineTo(tgt.x, tgt.y);
      ctx.stroke();
    });

    // Draw arrowheads
    ctx.fillStyle = 'hsl(265,85%,65%,0.4)';
    edges.forEach(e => {
      const src = positions[e.source];
      const tgt = positions[e.target];
      if (!src || !tgt) return;
      const dx = tgt.x - src.x, dy = tgt.y - src.y;
      const len = Math.sqrt(dx*dx + dy*dy);
      if (len < 1) return;
      const norm = { x: dx/len, y: dy/len };
      const ax = tgt.x - norm.x * 12;
      const ay = tgt.y - norm.y * 12;
      ctx.beginPath();
      ctx.moveTo(ax, ay);
      ctx.lineTo(ax - norm.x*8 + norm.y*4, ay - norm.y*8 - norm.x*4);
      ctx.lineTo(ax - norm.x*8 - norm.y*4, ay - norm.y*8 + norm.x*4);
      ctx.fill();
    });

    // Draw nodes
    Object.values(positions).forEach(pos => {
      // Circle
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, 7, 0, Math.PI * 2);
      ctx.fillStyle = pos.color;
      ctx.fill();
      ctx.strokeStyle = 'hsl(230,22%,8%)';
      ctx.lineWidth = 2;
      ctx.stroke();

      // Label
      ctx.fillStyle = 'hsl(220,25%,85%)';
      ctx.font = '10px Inter, sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(pos.label, pos.x, pos.y + 18);
    });

    if (legend) {
      legend.textContent = `${nodeCount} files · ${edges.length} dependencies shown`;
    }
  },
};
