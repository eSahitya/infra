#!/bin/bash
# Pull-based deploy. Run on the server by a systemd timer (see systemd/).
# Updates infra and web from GitHub, then deploys every book in books.txt whose repo has a new commit.
set -euo pipefail
INFRA="$(cd "$(dirname "$0")/.." && pwd)"
cd "$INFRA"
STATE="${STATE_DIR:-$HOME/.esahitya-state}"
mkdir -p "$STATE/books"
exec 9>"$STATE/lock"
flock -n 9 || { echo "another sync is running"; exit 0; }
log() { echo "$(date -u +%FT%TZ) $*"; }

# 1. Infra itself. If it changed, re-run with the new copy of this script.
before=$(git rev-parse HEAD)
git pull --ff-only --quiet
if [ "$before" != "$(git rev-parse HEAD)" ] && [ -z "${SYNC_REEXEC:-}" ]; then
	log "infra updated, rebuilding container"
	SYNC_REEXEC=1 exec "$INFRA/scripts/sync.sh"
fi
INFRA_CHANGED=
[ "$(cat "$STATE/infra.sha" 2>/dev/null || true)" != "$(git rev-parse HEAD)" ] && INFRA_CHANGED=1

# 2. Web code (bind-mounted into the container; PHP needs a restart because opcache does not check timestamps).
[ -f .env ] && . ./.env
WEB="$(cd "${WEB_DIR:-../web}" && pwd)"
git -C "$WEB" pull --ff-only --quiet
WEB_CHANGED=
[ "$(cat "$STATE/web.sha" 2>/dev/null || true)" != "$(git -C "$WEB" rev-parse HEAD)" ] && WEB_CHANGED=1

if [ -n "$INFRA_CHANGED" ]; then
	# Create the audio folder ourselves: if Docker creates it for the mount, root owns it and rsync can't write to it.
	mkdir -p "${AUDIO_DIR:-../audio}"
	log "docker compose up --build"
	docker compose up -d --build
	# `up` leaves Caddy running when only its mounted config changed.
	docker compose restart caddy
fi
if [ -n "$INFRA_CHANGED$WEB_CHANGED" ]; then
	log "restarting php-fpm"
	docker compose exec -T app service php8.5-fpm restart
	# Apache reads its config (a symlink into web/config) only at start, so reload it when the code or config changed.
	docker compose exec -T app sh -c 'apachectl configtest && service apache2 reload' || log "Apache reload failed"
fi
git rev-parse HEAD > "$STATE/infra.sha"
git -C "$WEB" rev-parse HEAD > "$STATE/web.sha"

# 3. Books. Redeploy everything when the web code changed, since templates and the deploy script are shared.
failed=0
while read -r url; do
	case "$url" in ""|\#*) continue ;; esac
	name=$(basename "${url%.git}")
	sha=$(git ls-remote "$url" HEAD | cut -f1)
	[ -n "$sha" ] || { log "cannot reach $url"; failed=1; continue; }
	if [ "$sha" = "$(cat "$STATE/books/$name" 2>/dev/null || true)" ] && [ -z "$WEB_CHANGED" ]; then continue; fi
	log "deploying $name at ${sha:0:8}"
	if "$INFRA/scripts/add-book.sh" "$url"; then
		echo "$sha" > "$STATE/books/$name"
		log "deployed $name"
	else
		log "FAILED $name"; failed=1
	fi
done < "$INFRA/books.txt"
exit $failed
