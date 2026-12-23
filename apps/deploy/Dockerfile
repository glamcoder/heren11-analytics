# HS11 tagger runtime: Python (stdlib only), ffprobe for matching local video
# files by duration, and git for publishing tags as pull requests. The repository itself is mounted at /repo by compose.yaml,
# so `git pull` and a container restart update the code without a rebuild.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TAGGER_HOST=0.0.0.0 \
    TAGGER_PORT=8765

WORKDIR /repo
EXPOSE 8765
# Healthy when the server answers; 401 (not through Cloudflare Access) counts as up.
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD python3 -c "import sys, urllib.request as u, urllib.error as e; exec('try: u.urlopen(\'http://127.0.0.1:8765/api/config\', timeout=4)\nexcept e.HTTPError as x: sys.exit(x.code != 401)')"
CMD ["python3", "/repo/apps/tagger/tagger_server.py"]
