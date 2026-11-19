"""GreenWardrobe Backend Runner.

Provides a clean entry point to start the development server using uvicorn.
Usage:
    python run.py
"""

import os
import sys
from pathlib import Path
import uvicorn

# Auto-add backend directory to sys.path so app module is always resolvable
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.core.config import settings

if __name__ == "__main__":
    app_dir = Path(__file__).resolve().parent / "app"

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        reload=settings.DEBUG,
        reload_dirs=[str(app_dir)] if settings.DEBUG else None,
        reload_excludes=[".git", ".idea", "*.pyc", "__pycache__", "frontend", "computer-vision", "tests", "dist", "node_modules"],
        log_level="info",
    )
