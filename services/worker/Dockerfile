# CLOSEOUT worker — FastAPI API + analysis engines + in-process job worker
FROM python:3.11-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# git is required for repository ingestion + delivery; curl fetches the docker CLI
# (used only for sandboxed job execution when the docker socket is mounted).
RUN apt-get update && apt-get install -y --no-install-recommends \
    git ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && (curl -fsSL "https://download.docker.com/linux/static/stable/$(uname -m)/docker-24.0.9.tgz" -o /tmp/d.tgz \
        && tar -xzf /tmp/d.tgz -C /tmp docker/docker \
        && mv /tmp/docker/docker /usr/local/bin/docker \
        && rm -rf /tmp/d.tgz /tmp/docker) \
    || echo "docker CLI not installed (sandbox execution will require it at runtime)"

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Non-root runtime user; data dir is a mounted volume.
RUN useradd -m -u 10001 closeout && mkdir -p /data && chown -R closeout:closeout /app /data
ENV CLOSEOUT_DATA_DIR=/data
USER closeout

EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
