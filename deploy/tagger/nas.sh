#!/bin/sh
# Runs on the NAS (POSIX sh). deploy.sh calls it over SSH; you can also run it by hand:
#   sudo sh <NAS_DIR>/app/deploy/tagger/nas.sh <NAS_DIR> status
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
#   .env      settings and secrets (written by deploy.sh, mode 600)
#
# Commands:
#   activate  swap app.new in, (re)build and start, check it answers; roll back on failure
#   rollback  swap app.old back in and restart
#   status | logs | restart | down
set -eu

NAS_DIR=${1:?usage: nas.sh NAS_DIR activate|rollback|status|logs|restart|down}
CMD=${2:?usage: nas.sh NAS_DIR activate|rollback|status|logs|restart|down}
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
  [ -f "$NAS_DIR/app/deploy/tagger/compose.yaml" ] || die "nothing deployed in $NAS_DIR/app"
  cd "$NAS_DIR/app/deploy/tagger"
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

# The tagger answers 401 (login required) once it is up.
probe() {
  compose exec -T tagger python3 -c "import sys, urllib.request as u, urllib.error as e
try: u.urlopen('http://127.0.0.1:8765/api/config', timeout=4)
except e.HTTPError as x: sys.exit(x.code != 401)
except Exception: sys.exit(1)" >/dev/null 2>&1
}

wait_up() {
  i=0
  while [ $i -lt 30 ]; do
    probe && return 0
    i=$((i + 1)); sleep 2
  done
  return 1
}

start() {
  # start runs inside `if`, where set -e is off: fail here, or a probe could pass
  # against the old container that a failed `up` left running.
  if ! compose up -d --build --force-recreate --remove-orphans; then
    say "docker compose up failed" >&2
    return 1
  fi
  if wait_up; then
    say "tagger is up: revision $(cat "$NAS_DIR/app/REVISION" 2>/dev/null || echo unknown)"
    return 0
  fi
  say "tagger did not answer within 60 s; last log lines:" >&2
  compose logs --tail 30 tagger >&2 || true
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
    ;;
  logs) compose logs --tail 100 ;;
  restart) start ;;
  down) compose down ;;
  *) die "unknown command: $CMD" ;;
esac
