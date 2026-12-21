#!/bin/bash
# Add or update a book on the running site.
# Usage: scripts/add-book.sh <git-url-or-local-path>
# A GitHub URL is cloned by the server (private repos need a deploy key on the server);
# a local path is copied into the container (handy for testing).
# Set DEPLOY_ARGS=--no-epubcheck to skip epub validation, and COMPOSE_FILES to pass -f options.
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="${1:?usage: add-book.sh <git-url-or-local-path>}"
NAME="$(basename "${SRC%.git}")"
C="docker compose ${COMPOSE_FILES:-}"

if [ -d "$SRC" ]; then
	$C exec -T app rm -rf "/tmp/$NAME"
	docker cp "$SRC" "$($C ps -q app):/tmp/$NAME"
	$C exec -T app chown -R root:root "/tmp/$NAME"
	SRC="/tmp/$NAME"
fi

$C exec -T -e SRC="$SRC" -e NAME="$NAME" -e DEPLOY_ARGS="${DEPLOY_ARGS:-}" app bash -euo pipefail -c '
	tmp="/tmp/$NAME.bare"
	rm -rf "$tmp"
	git clone --quiet --bare "$SRC" "$tmp"
	# The site names each repository after the book identifier, for example premchand_idgah.git.
	id=$(git -C "$tmp" show HEAD:src/epub/content.opf | { grep -oE "<dc:identifier id=\"uid\">https://esahitya.org/ebooks/[^<]+" || true; } | sed "s|.*/ebooks/||; s|/|_|g")
	if [ -z "$id" ]; then
		echo "Error: no https://esahitya.org/ebooks/... identifier in src/epub/content.opf at HEAD of $SRC. Is the work committed?" >&2
		exit 1
	fi
	dest="/standardebooks.org/ebooks/$id.git"
	rm -rf "$dest"; mv "$tmp" "$dest"
	export PATH=/standardebooks.org/web/.venv/bin:$PATH
	/standardebooks.org/web/scripts/deploy-ebook-to-www-hindi --no-bulk-downloads $DEPLOY_ARGS --group se "$dest"
	service php8.5-fpm restart
'
