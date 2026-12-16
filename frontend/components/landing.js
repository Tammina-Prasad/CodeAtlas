/**
 * landing.js — Landing page component.
 * Rendered when no repo is loaded. Shows hero + features + CTA.
 */

function renderLanding() {
  return `
    <div id="landing-page">

      <!-- Hero -->
      <div class="hero-eyebrow">
        <span>🤖</span> Powered by RAG + Tree-sitter + GPT-4o-mini
      </div>

      <h1 class="hero-title">
        Understand Any<br/>
        <span class="gradient-text">Codebase Instantly</span>
      </h1>

      <p class="hero-sub">
        Upload a GitHub repository and ask deep questions about its architecture,
        functions, and logic. Get precise answers with exact file and line references.
      </p>

      <div class="hero-cta">
        <button class="btn btn-primary btn-lg" id="hero-start-btn" onclick="Router.go('ingest')">
          🚀 Get Started — It's Free
        </button>
        <button class="btn btn-secondary btn-lg" onclick="UI.showDemo()">
          ▶ Watch Demo
        </button>
      </div>

      <!-- Feature Cards -->
      <div class="features-grid">
        ${FEATURES.map(f => `
          <div class="feature-card">
            <div class="feature-icon">${f.icon}</div>
            <div class="feature-title">${f.title}</div>
            <div class="feature-desc">${f.desc}</div>
          </div>
        `).join('')}
      </div>

    </div>
  `;
}

const FEATURES = [
  {
    icon: '🌲',
    title: 'Tree-sitter Parsing',
    desc: 'Extracts functions, classes, and methods using real syntax trees — not naive text splitting.',
  },
  {
    icon: '🔍',
    title: 'Semantic Search',
    desc: 'FAISS vector search with MMR diversity ensures the most relevant, non-redundant code chunks.',
  },
  {
    icon: '📍',
    title: 'File + Line References',
    desc: 'Every answer cites exact file paths and line numbers — no hallucination.',
  },
  {
    icon: '🧠',
    title: 'Chat Memory',
    desc: 'Follow-up questions maintain full conversation context for deep multi-turn exploration.',
  },
  {
    icon: '🐛',
    title: 'Bug Detection',
    desc: 'Static analysis catches anti-patterns, hardcoded secrets, and code smells across all files.',
  },
  {
    icon: '🗺️',
    title: 'Dependency Map',
    desc: 'Visual import graph shows how files relate to each other across the entire codebase.',
  },
];
