# eSahitya infrastructure

Docker setup for running the eSahitya site (`eSahitya/web`): the app container (Apache, PHP-FPM,
MariaDB, Manticore search) behind Caddy, which gets and renews the HTTPS certificate by itself.

## Layout on the server

    ~/esahitya/web      a checkout of eSahitya/web
    ~/esahitya/infra    a checkout of this repo
    ~/esahitya/audio    narrated audio clips, served at /audio/ (not in git)

Books, the database, the search index, secrets and certificates live in Docker volumes, so
rebuilding the containers does not lose them.

## Test locally

    echo "127.0.0.1 esahitya.org" | sudo tee -a /etc/hosts
    SITE_DOMAIN=esahitya.org docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
    export COMPOSE_FILES="-f docker-compose.yml -f docker-compose.local.yml"
    DEPLOY_ARGS=--no-epubcheck scripts/add-book.sh ../books/premchand-idgah
    # then open https://esahitya.org (accept the local certificate)

## Production

    cp .env.example .env
    docker compose up -d --build

Point the DNS A record for `esahitya.org` (and `www`) at the server first, with ports 80 and 443 open.

## Adding a book

    scripts/add-book.sh git@github.com:eSahitya/<book-repo>.git

The server needs read access to the book repo, for example a deploy key. Epub validation runs by
default; set `DEPLOY_ARGS=--no-epubcheck` to skip it.

## Adding narrated audio

Clips are named after the text they read; `scripts/audio-import` in the web repo does the naming.
Copy them up with rsync, which skips files already on the server. No deploy is needed: the
read-aloud player finds a clip as soon as the file is there.

    rsync -av ../audio/ ubuntu@esahitya.org:esahitya/audio/

## Updating the site

    scripts/update.sh

## Known gaps

- Book identifiers in the epub metadata still use `https://standardebooks.org/ebooks/...`; the deploy
  script and `EBOOKS_IDENTIFIER_ROOT` expect that.
- No backups yet. Back up the `ebooks`, `mysql` and `state` volumes.
