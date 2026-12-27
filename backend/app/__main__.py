"""
Running `python -m app` is not the correct way to start PHANTOM.

Start the backend from the `backend/` directory:

    cd backend
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

For development with auto-reload:

    cd backend
    uvicorn app.main:app --reload

Do not run `python main.py` from inside the `app/` directory.
The `app` package must be importable as a top-level package, which
requires the working directory to be `backend/`.
"""
import sys

print(__doc__)
sys.exit(1)
