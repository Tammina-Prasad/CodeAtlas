'use strict';

// The preview uses fixtures. Production requests continue to use the real backend.
if (new URLSearchParams(location.search).get('demo') === '1' || location.protocol === 'file:') {
  window.CodeAtlasDemo = {
    ready: false,
    files: [
      {path:'sample/main.py', language:'python', num_chunks:2},
      {path:'sample/service.py', language:'python', num_chunks:1},
    ],
    load() { this.ready = true; },
    async request(path, method, body) {
      await new Promise(resolve => setTimeout(resolve, 250));
      const files = {repo_name:'Sample repository (demo)', files:this.files, total_files:2, total_chunks:3};
      if (path === '/api/health') return {vector_store_loaded:this.ready, repo_name:files.repo_name, total_chunks:3};
      if (path === '/api/ingest') {
        throw new Error('Preview mode uses sample data. Click Watch Demo on the homepage to explore it. Real ingestion requires the backend.');
      }
      if (path === '/api/reset') { this.ready = false; return {status:'ok'}; }
      if (!this.ready) throw new Error('Open Watch Demo to load the sample repository.');
      if (path === '/api/files') return files;
      if (path === '/api/chat') return {
        answer:'**Frontend demo — fixed sample response**\n\nThe sample application starts in `sample/main.py`, which imports `greet` from `sample/service.py`. The service formats a greeting. These are fictional files for verifying the interface.\n\nUse the backend for answers about an actual repository.',
        intent:'explanation', confidence:1, tokens_used:0,
        references:[{file:'sample/main.py', start_line:1, end_line:3, language:'python', chunk_type:'module', name:'main', similarity_score:1, snippet:'from service import greet\n\nprint(greet("Developer"))'}],
      };
      if (path === '/api/summary') return {
        ...files, languages:{python:2},
        summary:'Demo data. This fictional Python application imports a greeting function from a service module. It illustrates repository summaries and file references.',
      };
      if (path === '/api/file-summary') return {
        summary:'Demo data. ' + (body.file_path === 'sample/main.py' ? 'Entry point that calls the greeting service.' : 'Defines the greeting function.'),
        functions:body.file_path === 'sample/service.py' ? ['greet'] : [],
        classes:[], num_lines:3,
      };
      if (path === '/api/analyze/bugs') return {
        issues:[{file:'sample/main.py', line:3, severity:'info', category:'demo_example', description:'Sample finding for verifying the analysis interface.', suggestion:'Run the real backend to analyze your own source files.'}],
      };
      if (path === '/api/analyze/dependencies') return {
        nodes:['sample/main.py','sample/service.py'],
        edges:[{source:'sample/main.py', target:'sample/service.py'}],
      };
      throw new Error('Unsupported preview request.');
    },
  };
}
