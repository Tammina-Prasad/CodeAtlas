"""Start the CodeAtlas API and serve the existing frontend."""
import importlib.util
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

def main():
    if sys.version_info < (3, 11):
        print("CodeAtlas requires Python 3.11 or newer.")
        return 1
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass

    required = {
        "fastapi": "fastapi", "uvicorn": "uvicorn", "pydantic": "pydantic",
        "dotenv": "python-dotenv", "git": "gitpython", "numpy": "numpy",
        "groq": "groq", "tiktoken": "tiktoken", "faiss": "faiss-cpu",
        "sentence_transformers": "sentence-transformers",
    }
    missing = [package for module, package in required.items() if importlib.util.find_spec(module) is None]
    if missing:
        print("Missing backend dependencies: " + ", ".join(missing))
        print("Run setup_backend.cmd once, then start_backend.cmd.")
        return 1

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    url = f"http://{host}:{port}/"
    print(f"Starting CodeAtlas at {url}", flush=True)
    print("API documentation is available at /docs.", flush=True)
    if not os.getenv("GROQ_API_KEY"):
        print("Set GROQ_API_KEY in .env and restart to enable AI chat and summaries.", flush=True)

    def open_when_ready():
        for _ in range(60):
            try:
                with socket.create_connection((host, port), timeout=0.5):
                    webbrowser.open(url)
                    return
            except OSError:
                time.sleep(0.5)

    try:
        import uvicorn
        from backend.app import app
        threading.Thread(target=open_when_ready, daemon=True).start()
        uvicorn.run(app, host=host, port=port)
    except Exception as error:
        print(f"Could not start CodeAtlas: {error}")
        print("Run setup_backend.cmd to install compatible packages in the project environment.")
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
