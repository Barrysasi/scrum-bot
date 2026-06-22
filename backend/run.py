from pathlib import Path
import os
import sys

import uvicorn

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Make the app package visible to uvicorn's reload subprocess as well.
existing_pythonpath = os.environ.get("PYTHONPATH")
os.environ["PYTHONPATH"] = (
    f"{BASE_DIR}{os.pathsep}{existing_pythonpath}"
    if existing_pythonpath
    else str(BASE_DIR)
)

if __name__ == "__main__":
    # Keep the startup command simple: `python run.py`
    # The app itself remains FastAPI; this just wraps the server launch in Python.
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(BASE_DIR / "app")],
    )
