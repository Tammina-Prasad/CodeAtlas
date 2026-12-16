/**
 * references.js — Code reference panel (standalone page or modal).
 * Used inside chat message bubbles (see chat.js).
 * This file primarily exports helper utilities for rendering references.
 */

const References = {
  renderIngestPage() {
    return `
      <div id="ingest-page">
        <div class="page-header">
          <h1 class="page-title">📤 Upload Repository</h1>
          <p class="page-subtitle">
            Connect a GitHub repository or point to a local folder.
            The system will parse, embed, and index all source files.
          </p>
        </div>

        <div class="glass-card">
          <form onsubmit="event.preventDefault(); Ingest.start()">
          <!-- GitHub URL input -->
          <div class="form-group">
            <label class="form-label" for="repo-url-input">GitHub Repository URL</label>
            <input
              type="url"
              id="repo-url-input"
              class="form-input"
              placeholder="https://github.com/username/repository"
            />
          </div>

          <div class="form-group">
            <label class="form-label" for="branch-input">Branch (optional)</label>
            <input
              type="text"
              id="branch-input"
              class="form-input"
              placeholder="main"
              value="main"
            />
          </div>

          <div class="form-divider">OR</div>

          <div class="form-group">
            <label class="form-label" for="local-path-input">Local Repository Path</label>
            <input
              type="text"
              id="local-path-input"
              class="form-input"
              placeholder="C:\\Users\\you\\my-project"
            />
          </div>

          <button class="btn btn-primary w-full" id="ingest-btn" type="submit">
            🚀 Start Ingestion
          </button>

          </form>
          <!-- Progress section -->
          <div class="progress-wrapper" id="progress-wrapper">
            <div class="progress-label">
              <span id="progress-msg">Initializing...</span>
              <span id="progress-pct">0%</span>
            </div>
            <div class="progress-bar-track">
              <div class="progress-bar-fill" id="progress-fill" style="width:0%"></div>
            </div>
          </div>

          <!-- Stats (shown after completion) -->
          <div class="ingest-stats hidden" id="ingest-stats">
            <div class="stat-card">
              <div class="stat-value" id="stat-files">0</div>
              <div class="stat-label">Files</div>
            </div>
            <div class="stat-card">
              <div class="stat-value" id="stat-chunks">0</div>
              <div class="stat-label">Chunks</div>
            </div>
            <div class="stat-card">
              <div class="stat-value" id="stat-langs">0</div>
              <div class="stat-label">Languages</div>
            </div>
          </div>
        </div>

        <!-- Tips -->
        <div style="margin-top:var(--sp-6);">
          <div class="nav-section-label">💡 Tips</div>
          <div style="display:flex;flex-direction:column;gap:var(--sp-2);margin-top:var(--sp-3);">
            ${INGEST_TIPS.map(tip => `
              <div style="display:flex;gap:var(--sp-3);align-items:flex-start;font-size:0.82rem;color:var(--clr-text-secondary);">
                <span style="color:var(--clr-accent-1);flex-shrink:0;">✦</span>
                <span>${tip}</span>
              </div>
            `).join('')}
          </div>
        </div>
      </div>
    `;
  },
};

const INGEST_TIPS = [
  'Supports Python, JavaScript, TypeScript, Java, Go, Rust, C/C++, C#, Ruby, PHP, Kotlin, and Swift.',
  'Large repos may take 1–3 minutes to embed. A shallow clone is used for speed.',
  'The vector index is saved to disk — subsequent loads are near-instant.',
  'For private repos, clone locally first and provide the local path.',
  'Each function and class is treated as an individual chunk for precise retrieval.',
];

// -----------------------------------------------------------------------
// Ingestion controller
// -----------------------------------------------------------------------
const Ingest = {
  _polling: null,

  async start() {
    if (AppState.ingesting) return;
    const urlInput   = document.getElementById('repo-url-input');
    const pathInput  = document.getElementById('local-path-input');
    const branchInput= document.getElementById('branch-input');
    const btn        = document.getElementById('ingest-btn');

    const repoUrl   = urlInput?.value.trim() || '';
    const localPath = pathInput?.value.trim() || '';
    const branch    = branchInput?.value.trim() || 'main';

    if (!repoUrl && !localPath) {
      UI.toast('Please enter a GitHub URL or a local path.', 'error');
      return;
    }

    // UI — loading state
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Ingesting...';

    const progressWrapper = document.getElementById('progress-wrapper');
    if (progressWrapper) progressWrapper.classList.add('visible');

    this._setProgress(5, 'Loading repository...');

    // Start polling progress
    this._polling = setInterval(() => this._pollProgress(), 1000);

    try {
      const body = {};
      if (repoUrl)   body.repo_url   = repoUrl;
      if (localPath) body.local_path = localPath;
      body.branch = branch;

      const data = await API.post('/api/ingest', body);

      clearInterval(this._polling);
      this._setProgress(100, 'Ingestion complete! ✅');

      // Show stats
      const statsEl = document.getElementById('ingest-stats');
      if (statsEl) {
        statsEl.classList.remove('hidden');
        document.getElementById('stat-files').textContent  = data.files_processed;
        document.getElementById('stat-chunks').textContent = data.chunks_created;
        document.getElementById('stat-langs').textContent  = data.languages.length;
      }

      // Update global state
      AppState.repoReady  = true;
      AppState.repoName   = data.repo_name;
      AppState.totalChunks = data.chunks_created;

      // Load file list
      await App.loadFiles();
      App.refreshSidebar();

      UI.toast(`✅ "${data.repo_name}" ingested — ${data.chunks_created} chunks ready!`, 'success');

      // Navigate to chat after short delay
      setTimeout(() => {
        if (btn.isConnected && !AppState.ingesting) Router.go('chat');
      }, 1500);

    } catch (err) {
      clearInterval(this._polling);
      this._setProgress(0, '');
      if (progressWrapper) progressWrapper.classList.remove('visible');
      UI.toast(`❌ Ingestion failed: ${err.message}`, 'error');
    }

    AppState.ingesting = false;
    App.refreshSidebar();
    btn.disabled = false;
    btn.innerHTML = '🚀 Start Ingestion';
  },

  async _pollProgress() {
    try {
      const data = await API.get('/api/ingest/progress');
      if (data.progress > 0) {
        this._setProgress(data.progress, data.message);
      }
    } catch (_) {}
  },

  _setProgress(pct, msg) {
    const fill = document.getElementById('progress-fill');
    const msgEl = document.getElementById('progress-msg');
    const pctEl = document.getElementById('progress-pct');
    if (fill)  fill.style.width = pct + '%';
    if (msgEl) msgEl.textContent = msg;
    if (pctEl) pctEl.textContent = Math.round(pct) + '%';
  },
};
