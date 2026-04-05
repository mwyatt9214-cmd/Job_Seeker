"""
Job_Seeker — FastAPI application entry point.
Run with: python src/main.py
"""
import os
import sys
from pathlib import Path

# Add project root to sys.path AND PYTHONPATH so uvicorn reloader subprocesses
# can import `src.*` modules without needing PYTHONPATH set in the shell.
_root = str(Path(__file__).parent.parent)
if _root not in sys.path:
    sys.path.insert(0, _root)
os.environ.setdefault("PYTHONPATH", _root)

import uvicorn

if __name__ == "__main__":
    uvicorn.run("src.api.routes:app", host="0.0.0.0", port=8000, reload=True)
