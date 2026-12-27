"""
PHANTOM backend startup helper.

Run this from the project root or the backend/ directory:

    python backend/start.py          # from project root
    python start.py                  # from backend/

It is equivalent to:

    cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
"""
from __future__ import annotations

import os
import sys

# Ensure the working directory is backend/ so `app` is importable.
backend_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(backend_dir)
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

import uvicorn  # noqa: E402 — import after path fix

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Start the PHANTOM backend.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", default=True)
    parser.add_argument("--no-reload", dest="reload", action="store_false")
    args = parser.parse_args()

    print(f"Starting PHANTOM backend on {args.host}:{args.port} (reload={args.reload})")
    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
