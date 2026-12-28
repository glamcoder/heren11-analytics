# HS11 MCP server runtime: the MCP SDK, and git for pulling match data from GitHub.
# The repository itself is mounted at /repo by apps/deploy/compose.yaml.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.txt

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8768

WORKDIR /repo
EXPOSE 8768
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s \
  CMD python3 -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8768/healthz', timeout=4)"
CMD ["python3", "/repo/apps/mcp/server.py"]
