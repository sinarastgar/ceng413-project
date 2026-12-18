"""Gunicorn settings. Everything can be changed with environment variables."""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '8080')}"  # all interfaces: needed inside a container
workers = int(os.environ.get("WEB_CONCURRENCY", "2"))
graceful_timeout = 20  # on SIGTERM, finish open requests for up to 20 seconds
accesslog = "-"
errorlog = "-"
# Build the app once in the master process, so the tables are created only once
# (not by every worker at the same time).
preload_app = True
# No control socket. Gunicorn 25.1+ opens one in $HOME/.gunicorn for the
# `gunicornc` tool; the container user has no home directory, so it only logged
# "Permission denied: '/home/appuser'" (TD-1). The app never uses gunicornc,
# and one management socket less is one thing less to protect.
control_socket_disable = True
