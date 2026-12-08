"""Entry point for gunicorn (production) and `python wsgi.py` (local)."""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # Local development only. In the container, gunicorn serves the app.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8080")))
