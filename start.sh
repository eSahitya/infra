#!/bin/bash
# Container entrypoint: wires the site's config into the system, starts MariaDB, Manticore,
# PHP-FPM and Apache, then keeps the container alive.
set -ex
W=/standardebooks.org/web
SITE=esahitya.org
cd "$W" || exit 1

# Internal TLS cert for Apache. The public certificate is handled by Caddy in front.
SSL=/standardebooks.org/state/ssl/$SITE
mkdir -p "$SSL" /etc/letsencrypt/live
[ -f "$SSL/privkey.pem" ] || openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
	-subj "/CN=$SITE" -keyout "$SSL/privkey.pem" -sha256 -out "$SSL/fullchain.pem"
ln -sfn "$SSL" /etc/letsencrypt/live/$SITE

# Secrets are generated once and kept in a volume.
SECRETS=/standardebooks.org/state/secrets
mkdir -p "$SECRETS"
if [ ! -f "$SECRETS/$SITE-secrets.ini" ]; then
	sed "s/^se.secrets.ebook_download.signing_key.*/se.secrets.ebook_download.signing_key = \"$(openssl rand -hex 32)\"/" \
		config/php/fpm/standardebooks.test-secrets.ini > "$SECRETS/$SITE-secrets.ini"
	chmod 640 "$SECRETS/$SITE-secrets.ini"; chgrp se-secrets "$SECRETS/$SITE-secrets.ini"
fi

[ -d vendor ] || composer install --no-dev
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install standardebooks; }
# Feed generation expects the tools' data files under /standardebooks.org/tools.
mkdir -p /standardebooks.org/tools/se
ln -sfn "$(.venv/bin/python -c 'import se,os;print(os.path.join(os.path.dirname(se.__file__),"data"))')" /standardebooks.org/tools/se/data

ln -sf $W/config/apache/$SITE.conf /etc/apache2/sites-available/
for d in cli fpm; do
	for v in /etc/php/*/$d; do
		ln -sf $W/config/php/fpm/$SITE.ini "$v/conf.d/"
		ln -sf "$SECRETS/$SITE-secrets.ini" "$v/conf.d/"
		# Loaded last, so a different public name (for example esahitya.test locally) wins.
		echo "app.site_domain = \"${SITE_DOMAIN:-$SITE}\"" > "$v/conf.d/zz-site-domain.ini"
	done
done
for v in /etc/php/*/fpm; do ln -sf $W/config/php/fpm/$SITE.conf "$v/pool.d/"; done
rm -f /etc/php/*/fpm/pool.d/www.conf
ln -sf $W/config/mariadb/99-se.cnf /etc/mysql/mariadb.conf.d/
mv -n /etc/manticoresearch/manticore.conf /etc/manticoresearch/manticore.conf.bak
ln -sf $W/config/manticore/manticore.conf /etc/manticoresearch/manticore.conf
mkdir -p /standardebooks.org/ebooks /var/log/local/apache
# Feed output directory that git does not track.
mkdir -p $W/www/feeds/onix

service mariadb start
# Create the schema only the first time; the database lives in a volume.
if [ ! -d /var/lib/mariadb/se ]; then
	mariadb < config/sql/se.sql; mariadb < config/sql/users.sql
	for f in config/sql/se/*.sql; do mariadb se < "$f"; done
fi
# Schema changes for databases created before them. Safe to repeat.
# Percent-encoded Devanagari source URLs are longer than the upstream 255 characters.
mariadb se -e 'ALTER TABLE EbookSources MODIFY Url varchar(1024) NOT NULL'
(searchd --config /etc/manticoresearch/manticore.conf &)
sleep 5
if ! mariadb -P9306 -h127.0.0.1 -e 'SHOW TABLES' 2>/dev/null | grep -q .; then
	for f in config/manticore/*.sql; do mariadb -P9306 -h127.0.0.1 < "$f"; done
fi
# Search index settings for indexes created before them. Safe to repeat.
# Devanagari vowel signs are part of words, and fuzzy search needs infixes.
if mariadb -P9306 -h127.0.0.1 -e "ALTER TABLE ebooks min_infix_len='2' charset_table='non_cont, U+0900..U+0963, U+0966..U+097F'"; then
	scripts/rebuild-search-db --ebooks-only || echo "Search index rebuild failed"
fi

a2dissite 000-default >/dev/null 2>&1 || true
a2ensite $SITE
service php8.5-fpm start
service apache2 restart
tail -f /dev/null
