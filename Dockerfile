# QualityTrack container image
# Pinned base image: an exact version and its digest, never "latest" (TD-2).
# The digest is the multi-platform index of the Docker Official Image
# python:3.13.18-slim-trixie (linux/amd64 manifest sha256:e123d49d…2168d),
# checked on 17 Dec 2026 with `docker buildx imagetools inspect` and the Docker
# Hub API. A tag can be pushed again; a digest cannot change. To update: pick the
# new tag, read its digest the same way, and change both together.
FROM python:3.13.18-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080

WORKDIR /app

# Apply published Debian security updates to the pinned base image
# (glibc, OpenSSL, zstd, shadow). The base stays pinned; this layer
# only installs fixed versions of packages the image already has.
# The build server caches this layer, so a plain rebuild does NOT fetch new
# fixes. To pull them in, change the date below: it changes the command and so
# the cache key. (The digest change in FROM also refreshes it.)
RUN echo "security updates as of 2026-12-17" \
 && apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && apt-get clean \
 && rm -rf /var/lib/apt/lists/*

# Dependencies first, so this layer is cached when only the code changes.
# After installing, remove pip itself and the bundled ensurepip wheels:
# the app never installs packages at runtime, and pip's vendored copies of
# msgpack, urllib3 and setuptools carry known HIGH vulnerabilities.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y pip \
 && rm -rf /usr/local/lib/python3.13/ensurepip/_bundled

COPY app ./app
COPY wsgi.py gunicorn.conf.py ./

# Run as a non-root user.
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001

EXPOSE 8080

# slim has no curl, so the health check uses Python.
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8080\")}/healthz', timeout=2)"

CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]
