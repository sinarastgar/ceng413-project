"""Gunicorn settings. Everything can be changed with environment variables."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8080')}"  # all interfaces: needed inside a container
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
graceful_timeout = 20  # on SIGTERM, finish open requests for up to 20 seconds
accesslog = "-"
errorlog = "-"
