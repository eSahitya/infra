#!/bin/bash
# Update the site code and restart. Run on the server from the infra directory.
set -euo pipefail
cd "$(dirname "$0")/.."
git -C "${WEB_DIR:-../web}" pull --ff-only
docker compose up -d --build
docker compose exec -T app service php8.5-fpm restart
