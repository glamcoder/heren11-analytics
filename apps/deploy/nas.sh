#!/bin/sh
# Runs on the NAS (POSIX sh). deploy.sh calls it over SSH; you can also run it by hand:
#   sudo sh <NAS_DIR>/app/apps/deploy/nas.sh <NAS_DIR> status
# Run it as root (deploy.sh does, with one sudo) or set DOCKER="sudo docker".
# As root it only moves folders it was given; files keep their owner.
#
# Layout under NAS_DIR:
#   app/      deployed code (git archive of one commit; REVISION names it)
#   app.new/  upload in progress      app.old/  previous release, for rollback
#   work/     tags and candidates (kept across deploys)
#   videos/   optional fallback video files (or VIDEO_DIR in .env)
#   publish/  working clone used by "Publish to GitHub" (kept across deploys)
#   data/     match data pulled by "Pull from GitHub" (kept across deploys)
#   mcp-data/ match data pulled by the MCP server (kept across deploys)
#   .env      settings and secrets (written by deploy.sh, mode 600)
#
# Commands:
#   activate  swap app.new in, (re)build and start the apps and the tunnel, check that
#             tagger and roster answer; roll back on failure.
#             The MCP server only gives a warning
#   rollback  swap app.old back in and restart
#   status | logs | restart | down
#
# activate, rollback and restart leave a running tunnel alone, unless its settings changed.
# Add --with-tunnel to restart it as well.
set -eu

NAS_DIR=${1:?usage: nas.sh NAS_DIR activate|rollback|status|logs|restart|down}
CMD=${2:?usage: nas.sh NAS_DIR activate|rollback|status|logs|restart|down}
WITH_TUNNEL=0
case ${3:-} in
  "") ;;
  --with-tunnel) WITH_TUNNEL=1 ;;
  *) printf 'error: unknown option: %s\n' "$3" >&2; exit 1 ;;
esac
DOCKER=${DOCKER:-docker}
PROJECT=hs11-tagger

# A command sent over SSH gets a short PATH without /usr/local/bin, where DSM installs
# Docker. Add it, and call docker by its full path so sudo finds it too.
PATH=/usr/local/bin:/usr/local/sbin:/usr/bin:/bin:/usr/sbin:/sbin:$PATH
export PATH
case $DOCKER in
  docker | *" docker")  # bare name, maybe after sudo; a full path is used as given
    bin=$(command -v docker || true)
    [ -n "$bin" ] || { printf 'error: docker not found on this host (is Container Manager installed?)\n' >&2; exit 1; }
    DOCKER="${DOCKER%docker}$bin"
    ;;
esac

say() { printf '%s\n' "$*"; }
die() { say "error: $*" >&2; exit 1; }

compose() {
  # A rollback may land on a release from before the apps/ folder.
  if [ -f "$NAS_DIR/app/apps/deploy/compose.yaml" ]; then cd "$NAS_DIR/app/apps/deploy"
  elif [ -f "$NAS_DIR/app/deploy/tagger/compose.yaml" ]; then cd "$NAS_DIR/app/deploy/tagger"
  else die "nothing deployed in $NAS_DIR/app"; fi
  if out=$($DOCKER compose version 2>&1); then
    $DOCKER compose -p "$PROJECT" --env-file "$NAS_DIR/.env" "$@"
  elif v1=$(command -v docker-compose); then  # Compose v1 (older DSM); keep a "sudo " prefix
    case $DOCKER in *" "*) prefix="${DOCKER% *} " ;; *) prefix="" ;; esac
    # shellcheck disable=SC2086
    $prefix$v1 -p "$PROJECT" --env-file "$NAS_DIR/.env" "$@"
  else
    die "'$DOCKER compose' failed: $out"
  fi
}

# The tagger answers 401 (not through Cloudflare Access) once it is up.
probe() {
  compose exec -T tagger python3 -c "import sys, urllib.request as u, urllib.error as e
try: u.urlopen('http://127.0.0.1:8765/api/config', timeout=4)
except e.HTTPError as x: sys.exit(x.code != 401)
except Exception: sys.exit(1)" >/dev/null 2>&1
}

# Releases from before the roster app don't have it, and a rollback may land on one.
has_roster() { compose config --services 2>/dev/null | grep -qx roster; }

probe_roster() {
  compose exec -T roster python3 -c "import urllib.request as u
u.urlopen('http://127.0.0.1:8766/healthz', timeout=4)" >/dev/null 2>&1
}

has_mcp() { compose config --services 2>/dev/null | grep -qx mcp; }

probe_mcp() {
  compose exec -T mcp python3 -c "import urllib.request as u
u.urlopen('http://127.0.0.1:8768/healthz', timeout=4)" >/dev/null 2>&1
}

tunnel_up() {  # "running", not merely present: with a wrong token it keeps restarting
  id=$(compose ps -q cloudflared 2>/dev/null | head -1)
  [ -n "$id" ] && [ "$($DOCKER inspect -f '{{.State.Status}}' "$id" 2>/dev/null)" = running ]
}

wait_up() {
  i=0
  while [ $i -lt "${WAIT_TRIES:-30}" ]; do  # every 2 s; tests use fewer
    if probe && { ! has_roster || probe_roster; }; then return 0; fi
    i=$((i + 1)); sleep 2
  done
  return 1
}

# --no-deps: starting the tunnel must not touch the apps. Without --force-recreate, compose
# keeps a running tunnel and replaces it only when its settings (such as the token) changed.
start_tunnel() {
  if [ "$WITH_TUNNEL" = 1 ] || ! tunnel_up; then
    compose up -d --no-deps --force-recreate cloudflared
  else
    compose up -d --no-deps cloudflared
  fi
}

# The MCP server is an extra: if it fails, say so and leave the other apps running.
start_mcp() {
  if compose up -d --build --force-recreate --no-deps mcp; then
    i=0
    while [ $i -lt "${WAIT_TRIES:-30}" ]; do
      if probe_mcp; then say "mcp is up"; return 0; fi
      i=$((i + 1)); sleep 2
    done
  fi
  say "warning: the MCP server did not start; the other apps are fine. Last log lines:" >&2
  compose logs --tail 30 mcp >&2 || true
  return 0
}

start() {
  # The apps are always recreated: their code folder was swapped.
  apps=tagger
  if has_roster; then apps="$apps roster"; fi
  # start runs inside `if`, where set -e is off: fail here, or a probe could pass
  # against the old container that a failed `up` left running.
  # shellcheck disable=SC2086
  if ! compose up -d --build --force-recreate --remove-orphans $apps || ! start_tunnel; then
    say "docker compose up failed" >&2
    return 1
  fi
  if wait_up; then
    if has_roster; then say "roster is up"; fi
    if has_mcp; then start_mcp; fi
    say "tagger is up: revision $(cat "$NAS_DIR/app/REVISION" 2>/dev/null || echo unknown)"
    return 0
  fi
  say "not every app answered within 60 s; last log lines:" >&2
  compose logs --tail 30 tagger >&2 || true
  if has_roster; then compose logs --tail 30 roster >&2 || true; fi
  return 1
}

case $CMD in
  activate)
    [ -d "$NAS_DIR/app.new" ] || die "no upload in $NAS_DIR/app.new"
    [ -f "$NAS_DIR/.env.new" ] && mv "$NAS_DIR/.env.new" "$NAS_DIR/.env"
    [ -f "$NAS_DIR/.env" ] || die "missing $NAS_DIR/.env"
    chmod 600 "$NAS_DIR/.env"
    rm -rf "$NAS_DIR/app.old"
    [ -d "$NAS_DIR/app" ] && mv "$NAS_DIR/app" "$NAS_DIR/app.old"
    mv "$NAS_DIR/app.new" "$NAS_DIR/app"
    if start; then exit 0; fi
    if [ -d "$NAS_DIR/app.old" ]; then
      say "rolling back to the previous release" >&2
      mv "$NAS_DIR/app" "$NAS_DIR/app.failed.$$"
      mv "$NAS_DIR/app.old" "$NAS_DIR/app"
      start || true
      rm -rf "$NAS_DIR/app.failed.$$"
    fi
    exit 1
    ;;
  rollback)
    [ -d "$NAS_DIR/app.old" ] || die "no previous release in $NAS_DIR/app.old"
    mv "$NAS_DIR/app" "$NAS_DIR/app.tmp.$$"
    mv "$NAS_DIR/app.old" "$NAS_DIR/app"
    mv "$NAS_DIR/app.tmp.$$" "$NAS_DIR/app.old"
    start
    ;;
  status)
    say "revision: $(cat "$NAS_DIR/app/REVISION" 2>/dev/null || echo none)"
    compose ps
    if probe; then say "tagger: answering"; else say "tagger: NOT answering"; fi
    if has_roster; then
      if probe_roster; then say "roster: answering"; else say "roster: NOT answering"; fi
    fi
    if has_mcp; then
      if probe_mcp; then say "mcp: answering"; else say "mcp: NOT answering"; fi
    fi
    if tunnel_up; then say "tunnel: running"; else say "tunnel: NOT running (start everything with: restart)"; fi
    ;;
  logs) compose logs --tail 100 ;;
  restart) start ;;
  down) compose down ;;
  *) die "unknown command: $CMD" ;;
esac
