#!/usr/bin/env bash
# Remote commands interpolate NAS_DIR and friends on purpose; load_remote validates them first.
# shellcheck disable=SC2029,SC2015
# Build and deploy the hosted tagger from this checkout to a NAS over SSH.
# See docs/video-tagger.md ("Hosting").
#
#   deploy/tagger/deploy.sh check        check settings, SSH and the NAS folder; change nothing
#   deploy/tagger/deploy.sh smoke        build the image here and test it on 127.0.0.1 (needs Docker)
#   deploy/tagger/deploy.sh deploy       tests, upload the committed HEAD, build and start on the NAS
#   deploy/tagger/deploy.sh status|logs|restart|rollback|down
#
# Options: --skip-tests (deploy only).
# Reads deploy/tagger/.env (tagger settings, secrets) and deploy/tagger/remote.env
# (where the NAS is); both are gitignored.
set -euo pipefail

HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
ENV_FILE=${TAGGER_DEPLOY_ENV:-$HERE/.env}
REMOTE_FILE=${TAGGER_REMOTE_ENV:-$HERE/remote.env}

say() { printf '%s\n' "$*"; }
ok() { printf '  ok    %s\n' "$*"; }
warn() { printf '  warn  %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

# Read KEY from a KEY=VALUE file without executing it (values may hold any character).
get() {
  local file=$1 key=$2 line value=""
  [ -f "$file" ] || { printf ''; return; }
  while IFS= read -r line || [ -n "$line" ]; do
    case $line in "$key="*) value=${line#"$key="} ;; esac
  done <"$file"
  value=${value%$'\r'}
  case $value in \"*\") value=${value#\"}; value=${value%\"} ;; \'*\') value=${value#\'}; value=${value%\'} ;; esac
  printf '%s' "$value"
}

load_remote() {
  [ -f "$REMOTE_FILE" ] || die "missing $REMOTE_FILE (copy remote.env.example and fill it in)"
  NAS_SSH=$(get "$REMOTE_FILE" NAS_SSH)
  NAS_DIR=$(get "$REMOTE_FILE" NAS_DIR)
  NAS_DOCKER=$(get "$REMOTE_FILE" NAS_DOCKER)
  NAS_DOCKER=${NAS_DOCKER:-sudo docker}
  [ -n "$NAS_SSH" ] || die "NAS_SSH is empty in remote.env"
  [[ $NAS_DIR =~ ^/[A-Za-z0-9._/-]+$ ]] || die "NAS_DIR must be an absolute path without spaces or quotes"
  [[ $NAS_DOCKER =~ ^[A-Za-z0-9\ ._/-]+$ ]] || die "NAS_DOCKER may only hold a plain command such as 'sudo docker'"
}

check_env() {
  local failed=0 user pw origin token puid pgid
  [ -f "$ENV_FILE" ] || die "missing $ENV_FILE (copy .env.example and fill it in)"
  user=$(get "$ENV_FILE" TAGGER_USER); pw=$(get "$ENV_FILE" TAGGER_PASSWORD)
  origin=$(get "$ENV_FILE" TAGGER_ORIGIN); token=$(get "$ENV_FILE" TUNNEL_TOKEN)
  puid=$(get "$ENV_FILE" PUID); pgid=$(get "$ENV_FILE" PGID)
  if [ -n "$user" ]; then ok "TAGGER_USER set"; else warn "TAGGER_USER is empty"; failed=1; fi
  if [ ${#pw} -ge 12 ]; then ok "TAGGER_PASSWORD has ${#pw} characters"; else warn "TAGGER_PASSWORD needs 12+ characters"; failed=1; fi
  if [[ $origin =~ ^https://[A-Za-z0-9.-]+$ ]]; then ok "TAGGER_ORIGIN $origin"; else warn "TAGGER_ORIGIN should be https://<tunnel hostname>, no path"; failed=1; fi
  if [ ${#token} -ge 50 ]; then ok "TUNNEL_TOKEN set"; else warn "TUNNEL_TOKEN missing or too short"; failed=1; fi
  if [[ $puid =~ ^[0-9]+$ && $pgid =~ ^[0-9]+$ ]]; then ok "PUID/PGID $puid:$pgid"; else warn "PUID and PGID must be numbers"; failed=1; fi
  local gh; gh=$(get "$ENV_FILE" GITHUB_TOKEN)
  if [ -z "$gh" ]; then ok "GITHUB_TOKEN not set: the Publish button stays hidden"
  elif [[ $gh == github_pat_* ]]; then ok "GITHUB_TOKEN set (fine-grained): Publish to GitHub enabled"
  else warn "GITHUB_TOKEN should be a fine-grained token (github_pat_…) limited to this repository"; failed=1; fi
  for k in REPO_DIR WORK_DIR PUBLISH_DIR DATA_DIR; do
    [ -z "$(get "$ENV_FILE" "$k")" ] || warn "$k in .env is ignored: deploy.sh sets it to the NAS layout"
  done
  return $failed
}

check_remote() {
  local out uid puid video
  out=$(ssh "$NAS_SSH" "id -u && { PATH=/usr/local/bin:\$PATH command -v docker >/dev/null && echo docker || true; } && command -v tar >/dev/null && echo tar && mkdir -p '$NAS_DIR' && test -w '$NAS_DIR' && echo writable" 2>&1) \
    || { warn "SSH to $NAS_SSH failed: $out"; return 1; }
  ok "SSH to $NAS_SSH"
  uid=$(printf '%s\n' "$out" | head -1)
  puid=$(get "$ENV_FILE" PUID)
  if [ "$uid" = "$puid" ]; then ok "NAS user id $uid matches PUID"
  else warn "NAS user id is $uid but PUID is $puid: the tagger may not be able to write tags, or you to sync them"; fi
  printf '%s\n' "$out" | grep -qx tar || { warn "tar not found on the NAS"; return 1; }
  printf '%s\n' "$out" | grep -qx docker || { warn "docker not found on the NAS (install Container Manager)"; return 1; }
  ok "docker installed"
  printf '%s\n' "$out" | grep -qx writable || { warn "$NAS_DIR is not writable for $NAS_SSH"; return 1; }
  ok "$NAS_DIR writable"
  video=$(get "$ENV_FILE" VIDEO_DIR)
  if [ -n "$video" ] && ! [[ $video =~ ^/[A-Za-z0-9._/-]+$ ]]; then
    warn "VIDEO_DIR must be an absolute path without spaces or quotes"; return 1
  elif [ -n "$video" ]; then
    if ssh "$NAS_SSH" "test -d '$video'"; then ok "VIDEO_DIR $video exists"; else warn "VIDEO_DIR $video not found on the NAS"; fi
  fi
}

cmd_check() {
  local failed=0
  say "Settings (deploy/tagger/.env):"; check_env || failed=1
  load_remote
  say "NAS ($NAS_SSH:$NAS_DIR):"; check_remote || failed=1
  say "Code:"
  ok "will deploy HEAD $(git -C "$REPO" rev-parse --short HEAD) ($(git -C "$REPO" rev-parse --abbrev-ref HEAD))"
  [ -z "$(git -C "$REPO" status --porcelain)" ] || warn "uncommitted changes are not deployed (only the committed HEAD is)"
  [ $failed -eq 0 ] && say "Ready to deploy." || die "fix the warnings above first"
}

# The .env sent to the NAS: yours, with paths set to the NAS layout.
remote_env() {
  grep -Ev '^(REPO_DIR|WORK_DIR|PUBLISH_DIR|DATA_DIR)=' "$ENV_FILE" || true
  printf 'REPO_DIR=%s/app\nWORK_DIR=%s/work\nPUBLISH_DIR=%s/publish\nDATA_DIR=%s/data\n' \
    "$NAS_DIR" "$NAS_DIR" "$NAS_DIR" "$NAS_DIR"
  [ -n "$(get "$ENV_FILE" VIDEO_DIR)" ] || printf 'VIDEO_DIR=%s/videos\n' "$NAS_DIR"
}

# Run nas.sh under sudo once (one password prompt) rather than sudo per docker call:
# DSM does not remember the password between sudo calls.
nas() {
  local prefix="" docker=$NAS_DOCKER
  case $NAS_DOCKER in "sudo "*) prefix="sudo "; docker=${NAS_DOCKER#sudo } ;; esac
  ssh -t "$NAS_SSH" "${prefix}env DOCKER='$docker' sh '$NAS_DIR/$1/deploy/tagger/nas.sh' '$NAS_DIR' $2"
}

cmd_deploy() {
  local skip_tests=$1 sha date
  check_env >/dev/null || { check_env || true; die "fix deploy/tagger/.env first"; }
  load_remote
  sha=$(git -C "$REPO" rev-parse "${TAGGER_DEPLOY_REF:-HEAD}^{commit}")
  date=$(git -C "$REPO" show -s --format=%cI "$sha")
  [ -z "$(git -C "$REPO" status --porcelain)" ] || say "note: uncommitted changes are not deployed"
  if [ "$skip_tests" = 0 ]; then
    say "Running tagger tests..."
    (cd "$REPO" && python3 -m unittest discover -s scripts -p 'test_tag*.py' -q) || die "tests failed; not deploying"
  fi
  say "Uploading ${sha:0:12} to $NAS_SSH:$NAS_DIR/app.new ..."
  ssh "$NAS_SSH" "rm -rf '$NAS_DIR/app.new' && mkdir -p '$NAS_DIR/app.new' '$NAS_DIR/work' '$NAS_DIR/videos' '$NAS_DIR/publish' '$NAS_DIR/data'"
  # Only committed, tracked files: nothing gitignored (video, work, secrets) can leave this machine this way.
  git -C "$REPO" archive --format=tar "$sha" \
    | ssh "$NAS_SSH" "tar -xf - -C '$NAS_DIR/app.new' && mkdir -p '$NAS_DIR/app.new/recordings/work' && echo '$sha' > '$NAS_DIR/app.new/REVISION' && echo '$date' > '$NAS_DIR/app.new/REVISION_DATE'"
  remote_env | ssh "$NAS_SSH" "umask 077 && cat > '$NAS_DIR/.env.new'"
  say "Activating on the NAS (Docker may ask for your NAS password)..."
  nas app.new activate
}

cmd_smoke() {
  command -v docker >/dev/null || die "Docker is not installed here"
  local name=hs11-tagger-smoke port=8797 pw work code
  pw="smoke-$(date +%s)-password"
  work=$(mktemp -d)
  trap 'docker rm -f '"$name"' >/dev/null 2>&1 || true; rm -rf "'"$work"'"' EXIT
  say "Building image..."
  docker build -q -t hs11-tagger:local "$HERE" >/dev/null
  docker rm -f "$name" >/dev/null 2>&1 || true
  # Same restrictions as compose.yaml; tags go to a throwaway folder, not your real work folder.
  docker run -d --name "$name" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" -e TAGGER_USER=smoke -e TAGGER_PASSWORD="$pw" \
    -v "$REPO":/repo:ro -v "$work":/repo/recordings/work -p "127.0.0.1:$port:8765" hs11-tagger:local >/dev/null
  for _ in $(seq 1 20); do
    curl -s -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 1
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/")
  [ "$code" = 401 ] && ok "no login: 401" || { docker logs "$name"; die "expected 401 without login, got $code"; }
  code=$(curl -s -o /dev/null -w '%{http_code}' -u "smoke:$pw" "http://127.0.0.1:$port/api/matches")
  [ "$code" = 200 ] && ok "with login: match list 200" || { docker logs "$name"; die "expected 200 with login, got $code"; }
  code=$(curl -s -o /dev/null -w '%{http_code}' -u "smoke:$pw" -H 'Content-Type: application/json' \
    -H 'Origin: https://evil.example' -d '{}' "http://127.0.0.1:$port/api/match/123456/event")
  [ "$code" = 403 ] && ok "cross-site save: 403" || die "expected 403 for a cross-site save, got $code"
  docker exec "$name" python3 -c "import urllib.request" && ok "container runs as $(docker exec "$name" id -u), read-only root"
  say "Smoke test passed."
}

main() {
  local cmd=${1:-} skip_tests=0
  shift || true
  for a in "$@"; do
    case $a in --skip-tests) skip_tests=1 ;; *) die "unknown option $a" ;; esac
  done
  case $cmd in
    check) cmd_check ;;
    smoke) cmd_smoke ;;
    deploy) cmd_deploy "$skip_tests" ;;
    status | logs | restart | rollback | down) load_remote; nas app "$cmd" ;;
    *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
}

main "$@"
