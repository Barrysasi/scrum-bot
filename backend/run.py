from pathlib import Path

import uvicorn


if __name__ == "__main__":
    # Keep the startup command simple: `python run.py`
    # The app itself remains FastAPI; this just wraps the server launch in Python.
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        reload_dirs=[str(Path(__file__).resolve().parent / "app")],
    )
