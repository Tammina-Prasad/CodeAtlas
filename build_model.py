import os
import sys
from pathlib import Path

# Add project root to path so we can import config
sys.path.append(str(Path(__file__).parent))

from sentence_transformers import SentenceTransformer
from backend.config import EMBEDDING_MODEL

def main():
    print(f"📥 Pre-downloading embedding model: {EMBEDDING_MODEL}")
    # Force download and cache the model
    model = SentenceTransformer(EMBEDDING_MODEL)
    print("✅ Embedding model successfully downloaded and cached.")

if __name__ == "__main__":
    main()
