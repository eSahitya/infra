#!/bin/bash
# Update the site code and restart. Run on the server from the infra directory.
set -euo pipefail
cd "$(dirname "$0")/.."
git -C "${WEB_DIR:-../web}" pull --ff-only
mkdir -p "${AUDIO_DIR:-../audio}"
docker compose up -d --build
docker compose exec -T app service php8.5-fpm restart
docker compose exec -T app sh -c 'apachectl configtest && service apache2 reload'
