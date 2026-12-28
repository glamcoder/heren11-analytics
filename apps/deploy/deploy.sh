#!/usr/bin/env bash
# Remote commands interpolate NAS_DIR and friends on purpose; load_remote validates them first.
# shellcheck disable=SC2029,SC2015
# Build and deploy the hosted apps (tagger, roster and MCP server) and their tunnel to a NAS over SSH.
# See docs/video-tagger.md ("Hosting"), docs/roster-app.md and docs/mcp-server.md.
#
#   apps/deploy/deploy.sh check        check settings, SSH and the NAS folder; change nothing
#   apps/deploy/deploy.sh smoke        build the images here and test them on 127.0.0.1 (needs Docker)
#   apps/deploy/deploy.sh deploy       upload the committed HEAD, build and start on the NAS
#   apps/deploy/deploy.sh status|logs|restart|rollback|down
#
# Options:
#   --with-tests   (deploy) run the tagger and roster tests first. GitHub runs them on every pull request.
#   --with-tunnel  (deploy, restart, rollback) restart the Cloudflare tunnel too. It is left running otherwise.
# Reads apps/deploy/.env (tagger settings, secrets) and apps/deploy/remote.env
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

# One SSH login for the whole run: later calls go through this connection, so a password
# is asked for once. It closes on exit, or by itself after two idle minutes.
SSH_DIR=""
SSH_OPTS=()
connect() {
  SSH_DIR=$(mktemp -d /tmp/hs11-ssh.XXXXXX)  # short: socket paths are limited to about 100 characters
  trap disconnect EXIT
  SSH_OPTS=(-o "ControlPath=$SSH_DIR/s")
  ssh "${SSH_OPTS[@]}" -o ControlMaster=yes -o ControlPersist=120 -fN "$NAS_SSH"
}
disconnect() {
  ssh "${SSH_OPTS[@]}" -O exit "$NAS_SSH" >/dev/null 2>&1 || true
  rm -rf "$SSH_DIR"
}
remote() { ssh "${SSH_OPTS[@]}" "$NAS_SSH" "$@"; }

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
  local failed=0 domain aud origin token puid pgid
  [ -f "$ENV_FILE" ] || die "missing $ENV_FILE (copy .env.example and fill it in)"
  domain=$(get "$ENV_FILE" TAGGER_ACCESS_DOMAIN); aud=$(get "$ENV_FILE" TAGGER_ACCESS_AUD)
  origin=$(get "$ENV_FILE" TAGGER_ORIGIN); token=$(get "$ENV_FILE" TUNNEL_TOKEN)
  puid=$(get "$ENV_FILE" PUID); pgid=$(get "$ENV_FILE" PGID)
  if [[ $domain =~ ^[a-z0-9-]+\.cloudflareaccess\.com$ ]]; then ok "TAGGER_ACCESS_DOMAIN $domain"; else warn "TAGGER_ACCESS_DOMAIN should be <team>.cloudflareaccess.com"; failed=1; fi
  if [[ $aud =~ ^[0-9a-f]{64}$ ]]; then ok "TAGGER_ACCESS_AUD set"; else warn "TAGGER_ACCESS_AUD should be the Access application's audience tag (64 characters, 0-9 and a-f)"; failed=1; fi
  if [[ $origin =~ ^https://[A-Za-z0-9.-]+$ ]]; then ok "TAGGER_ORIGIN $origin"; else warn "TAGGER_ORIGIN should be https://<tunnel hostname>, no path"; failed=1; fi
  if [ ${#token} -ge 50 ]; then ok "TUNNEL_TOKEN set"; else warn "TUNNEL_TOKEN missing or too short"; failed=1; fi
  if [[ $puid =~ ^[0-9]+$ && $pgid =~ ^[0-9]+$ ]]; then ok "PUID/PGID $puid:$pgid"; else warn "PUID and PGID must be numbers"; failed=1; fi
  local gh; gh=$(get "$ENV_FILE" GITHUB_TOKEN)
  if [ -z "$gh" ]; then ok "GITHUB_TOKEN not set: the Send tags button stays hidden"
  elif [[ $gh == github_pat_* ]]; then ok "GITHUB_TOKEN set (fine-grained): Send tags enabled"
  else warn "GITHUB_TOKEN should be a fine-grained token (github_pat_…) limited to this repository"; failed=1; fi
  local ro rw ru; ro=$(get "$ENV_FILE" ROSTER_ORIGIN); rw=$(get "$ENV_FILE" ROSTER_WRITERS); ru=$(get "$ENV_FILE" ROSTER_ALLOWED_USERS)
  if [ -z "$ro" ]; then ok "ROSTER_ORIGIN not set: the roster uses https://dwf.heren11.nl"
  elif [[ $ro =~ ^https://[A-Za-z0-9.-]+$ ]]; then ok "ROSTER_ORIGIN $ro"
  else warn "ROSTER_ORIGIN should be https://<tunnel hostname>, no path"; failed=1; fi
  local one='[A-Za-z]{3}[0-9][A-Za-z0-9]{3}'
  if [ -z "$rw" ]; then ok "ROSTER_WRITERS empty: the roster is read-only"
  elif [ "$rw" = "*" ]; then warn "ROSTER_WRITERS=*: everyone who can sign in can save to DWF"
  elif [[ $rw =~ ^$one(\ *,\ *$one)*$ ]]; then ok "ROSTER_WRITERS set: only the people named there can save to DWF"
  else warn "ROSTER_WRITERS takes relatienummers (like ABC1D2E) separated by commas, not usernames or emails"; failed=1; fi
  if [[ -n $ru && ! $ru =~ ^[0-9]+(\ *,\ *[0-9]+)*$ ]]; then
    warn "ROSTER_ALLOWED_USERS takes DWF account numbers separated by commas"; failed=1; fi
  local ma mo; ma=$(get "$ENV_FILE" MCP_ACCESS_AUD); mo=$(get "$ENV_FILE" MCP_ORIGIN)
  if [ -z "$ma" ]; then ok "MCP_ACCESS_AUD not set: the MCP server answers nobody"
  elif [ "$ma" = "$aud" ]; then warn "MCP_ACCESS_AUD is the tagger's tag: the MCP server needs its own Access application"; failed=1
  elif [[ $ma =~ ^[0-9a-f]{64}$ ]]; then ok "MCP_ACCESS_AUD set"
  else warn "MCP_ACCESS_AUD should be the audience tag of the MCP Access application (64 characters, 0-9 and a-f)"; failed=1; fi
  if [ -z "$mo" ]; then ok "MCP_ORIGIN not set: the MCP server uses https://mcp.heren11.nl"
  elif [[ $mo =~ ^https://[A-Za-z0-9.-]+$ ]]; then ok "MCP_ORIGIN $mo"
  else warn "MCP_ORIGIN should be https://<tunnel hostname>, no path"; failed=1; fi
  for k in REPO_DIR WORK_DIR PUBLISH_DIR DATA_DIR MCP_DATA_DIR; do
    [ -z "$(get "$ENV_FILE" "$k")" ] || warn "$k in .env is ignored: deploy.sh sets it to the NAS layout"
  done
  return $failed
}

check_remote() {
  local out uid puid video
  connect || { warn "SSH to $NAS_SSH failed"; return 1; }
  # Only looks. A missing folder is fine if its nearest existing parent is writable: deploy creates it.
  out=$(remote "id -u
    if PATH=/usr/local/bin:\$PATH command -v docker >/dev/null; then echo docker; fi
    if command -v tar >/dev/null; then echo tar; fi
    d='$NAS_DIR'
    if [ -d \"\$d\" ]; then found=writable; else found=creatable; fi
    while [ ! -d \"\$d\" ]; do d=\$(dirname \"\$d\"); done
    if [ -w \"\$d\" ]; then echo \$found; fi" 2>&1) \
    || { warn "SSH to $NAS_SSH failed: $out"; return 1; }
  ok "SSH to $NAS_SSH"
  uid=$(printf '%s\n' "$out" | head -1)
  puid=$(get "$ENV_FILE" PUID)
  if [ "$uid" = "$puid" ]; then ok "NAS user id $uid matches PUID"
  else warn "NAS user id is $uid but PUID is $puid: the tagger may not be able to write tags, or you to sync them"; fi
  printf '%s\n' "$out" | grep -qx tar || { warn "tar not found on the NAS"; return 1; }
  printf '%s\n' "$out" | grep -qx docker || { warn "docker not found on the NAS (install Container Manager)"; return 1; }
  ok "docker installed"
  if printf '%s\n' "$out" | grep -qx writable; then ok "$NAS_DIR writable"
  elif printf '%s\n' "$out" | grep -qx creatable; then ok "$NAS_DIR doesn't exist yet: deploy creates it"
  else warn "$NAS_DIR is not writable for $NAS_SSH"; return 1; fi
  video=$(get "$ENV_FILE" VIDEO_DIR)
  if [ -n "$video" ] && ! [[ $video =~ ^/[A-Za-z0-9._/-]+$ ]]; then
    warn "VIDEO_DIR must be an absolute path without spaces or quotes"; return 1
  elif [ -n "$video" ]; then
    if remote "test -d '$video'"; then ok "VIDEO_DIR $video exists"; else warn "VIDEO_DIR $video not found on the NAS"; fi
  fi
}

cmd_check() {
  local failed=0
  say "Settings (apps/deploy/.env):"; check_env || failed=1
  load_remote
  say "NAS ($NAS_SSH:$NAS_DIR):"; check_remote || failed=1
  say "Code:"
  ok "will deploy HEAD $(git -C "$REPO" rev-parse --short HEAD) ($(git -C "$REPO" rev-parse --abbrev-ref HEAD))"
  [ -z "$(git -C "$REPO" status --porcelain)" ] || warn "uncommitted changes are not deployed (only the committed HEAD is)"
  [ $failed -eq 0 ] && say "Ready to deploy." || die "fix the warnings above first"
}

# The .env sent to the NAS: yours, with paths set to the NAS layout.
remote_env() {
  grep -Ev '^(REPO_DIR|WORK_DIR|PUBLISH_DIR|DATA_DIR|MCP_DATA_DIR)=' "$ENV_FILE" || true
  printf 'REPO_DIR=%s/app\nWORK_DIR=%s/work\nPUBLISH_DIR=%s/publish\nDATA_DIR=%s/data\nMCP_DATA_DIR=%s/mcp-data\n' \
    "$NAS_DIR" "$NAS_DIR" "$NAS_DIR" "$NAS_DIR" "$NAS_DIR"
  [ -n "$(get "$ENV_FILE" VIDEO_DIR)" ] || printf 'VIDEO_DIR=%s/videos\n' "$NAS_DIR"
}

# Run nas.sh under sudo once (one password prompt) rather than sudo per docker call:
# DSM does not remember the password between sudo calls.
# nas RELEASE_FOLDER COMMAND [--with-tunnel]
nas() {
  local prefix="" docker=$NAS_DOCKER
  case $NAS_DOCKER in "sudo "*) prefix="sudo "; docker=${NAS_DOCKER#sudo } ;; esac
  # Releases from before the apps/ folder keep nas.sh in deploy/tagger/; one may still be running.
  ssh "${SSH_OPTS[@]}" -t "$NAS_SSH" "f='$NAS_DIR/$1/apps/deploy/nas.sh'; [ -f \"\$f\" ] || f='$NAS_DIR/$1/deploy/tagger/nas.sh'; ${prefix}env DOCKER='$docker' sh \"\$f\" '$NAS_DIR' $2 ${3:-}"
}

cmd_deploy() {
  local with_tests=$1 tunnel=$2 sha date
  check_env >/dev/null || { check_env || true; die "fix apps/deploy/.env first"; }
  load_remote
  sha=$(git -C "$REPO" rev-parse "${TAGGER_DEPLOY_REF:-HEAD}^{commit}")
  date=$(git -C "$REPO" show -s --format=%cI "$sha")
  [ -z "$(git -C "$REPO" status --porcelain)" ] || say "note: uncommitted changes are not deployed"
  if [ "$with_tests" = 1 ]; then
    say "Running tagger and roster tests..."
    (cd "$REPO" && python3 -m unittest discover -s scripts -p 'test_tag*.py' -q \
      && python3 -m unittest discover -s scripts -p 'test_roster_app.py' -q) || die "tests failed; not deploying"
  fi
  connect || die "SSH to $NAS_SSH failed"
  say "Uploading ${sha:0:12} to $NAS_SSH:$NAS_DIR/app.new ..."
  remote "rm -rf '$NAS_DIR/app.new' && mkdir -p '$NAS_DIR/app.new' '$NAS_DIR/work' '$NAS_DIR/videos' '$NAS_DIR/publish' '$NAS_DIR/data' '$NAS_DIR/mcp-data'"
  # Only committed, tracked files: nothing gitignored (video, work, secrets) can leave this machine this way.
  git -C "$REPO" archive --format=tar.gz "$sha" \
    | remote "tar -xzf - -C '$NAS_DIR/app.new' && mkdir -p '$NAS_DIR/app.new/recordings/work' && echo '$sha' > '$NAS_DIR/app.new/REVISION' && echo '$date' > '$NAS_DIR/app.new/REVISION_DATE'"
  remote_env | remote "umask 077 && cat > '$NAS_DIR/.env.new'"
  say "Activating on the NAS (sudo may ask for your NAS password)..."
  nas app.new activate "$tunnel"
}

cmd_smoke() {
  command -v docker >/dev/null || die "Docker is not installed here"
  local name=hs11-tagger-smoke port=8797 rname=hs11-roster-smoke rport=8798 mname=hs11-mcp-smoke mport=8799 work code
  work=$(mktemp -d)
  trap 'docker rm -f '"$name $rname $mname"' >/dev/null 2>&1 || true; rm -rf "'"$work"'"' EXIT
  say "Building image..."
  docker build -q -t hs11-tagger:local "$HERE" >/dev/null
  docker rm -f "$name" >/dev/null 2>&1 || true
  # Same restrictions as compose.yaml; tags go to a throwaway folder, not your real work folder.
  docker run -d --name "$name" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" -e TAGGER_ACCESS_DOMAIN=smoke.cloudflareaccess.com -e TAGGER_ACCESS_AUD="$(printf '0%.0s' {1..64})" \
    -v "$REPO":/repo:ro -v "$work":/repo/recordings/work -p "127.0.0.1:$port:8765" hs11-tagger:local >/dev/null
  for _ in $(seq 1 20); do
    curl -s -o /dev/null "http://127.0.0.1:$port/" && break
    sleep 1
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$port/")
  [ "$code" = 401 ] && ok "not through Cloudflare Access: 401" || { docker logs "$name"; die "expected 401 without Access, got $code"; }
  code=$(curl -s -o /dev/null -w '%{http_code}' -H 'Cf-Access-Jwt-Assertion: a.b.c' "http://127.0.0.1:$port/api/matches")
  [ "$code" = 401 ] && ok "made-up pass: 401" || die "expected 401 for a made-up pass, got $code"
  docker exec "$name" python3 -c "import sys; sys.path.insert(0, '/repo/apps/tagger'); import tagger_server as t
assert t.Tagger(t.REPO, '2026-27').matches()" && ok "match list can be read" || die "the match list can't be read in the container"
  docker exec "$name" python3 -c "import urllib.request" && ok "container runs as $(docker exec "$name" id -u), read-only root"
  docker rm -f "$rname" >/dev/null 2>&1 || true
  docker run -d --name "$rname" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 -e ROSTER_HOST=0.0.0.0 \
    -e ROSTER_ORIGIN=https://dwf.heren11.nl -v "$REPO/apps/roster":/app/apps/roster:ro \
    -p "127.0.0.1:$rport:8766" python:3.12-slim python3 /app/apps/roster/server.py >/dev/null
  for _ in $(seq 1 20); do
    curl -sf -o /dev/null "http://127.0.0.1:$rport/healthz" && break
    sleep 1
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$rport/")
  [ "$code" = 200 ] && ok "roster sign-in page: 200" || { docker logs "$rname"; die "expected 200 for the roster page, got $code"; }
  code=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$rport/api/state")
  [ "$code" = 401 ] && ok "rosters without signing in: 401" || die "expected 401 for rosters without a session, got $code"
  docker logs "$rname" 2>&1 | grep 'saving: off' >/dev/null && ok "roster saving is off by default" || die "roster saving should be off by default"
  docker build -q -t hs11-mcp:local "$REPO/apps/mcp" >/dev/null
  docker rm -f "$mname" >/dev/null 2>&1 || true
  docker run -d --name "$mname" --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" -e MCP_ACCESS_DOMAIN=smoke.cloudflareaccess.com -e MCP_ACCESS_AUD="$(printf '0%.0s' {1..64})" \
    -e MCP_ORIGIN=https://mcp.heren11.nl -v "$REPO":/repo:ro -p "127.0.0.1:$mport:8768" hs11-mcp:local >/dev/null
  for _ in $(seq 1 30); do
    curl -sf -o /dev/null "http://127.0.0.1:$mport/healthz" && break
    sleep 1
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:$mport/mcp")
  [ "$code" = 401 ] && ok "MCP server without a pass: 401" || { docker logs "$mname"; die "expected 401 from the MCP server, got $code"; }
  docker logs "$mname" 2>&1 | grep '^data .* loaded' >/dev/null && ok "MCP server read the match data" || { docker logs "$mname"; die "the MCP server can't read the match data"; }
  say "Smoke test passed."
}

main() {
  local cmd=${1:-} with_tests=0 tunnel=""
  shift || true
  for a in "$@"; do
    case $a in --with-tests) with_tests=1 ;; --with-tunnel) tunnel=$a ;; --skip-tests) ;; # the default now
      *) die "unknown option $a" ;; esac
  done
  case $tunnel:$cmd in
    :* | *:deploy | *:restart | *:rollback) ;;
    *) die "--with-tunnel works with deploy, restart and rollback" ;;
  esac
  case $cmd in
    check) cmd_check ;;
    smoke) cmd_smoke ;;
    deploy) cmd_deploy "$with_tests" "$tunnel" ;;
    status | logs | restart | rollback | down) load_remote; connect || die "SSH to $NAS_SSH failed"; nas app "$cmd" "$tunnel" ;;
    *) sed -n '4,16p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
}

main "$@"
