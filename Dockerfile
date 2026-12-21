FROM ubuntu:26.04
ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y wget ca-certificates sudo gnupg
RUN wget -q https://repo.manticoresearch.com/manticore-repo.noarch.deb \
 && dpkg -i manticore-repo.noarch.deb && rm manticore-repo.noarch.deb
RUN apt-get update && apt-get install -y git composer php-fpm php-cli php-gd php-xml php-apcu \
 php-mbstring php-intl php-curl php-zip php-mysql php-mailparse apache2 apache2-utils \
 libfcgi0ldbl ipv6calc mariadb-server attr libapache2-mod-xsendfile libimage-exiftool-perl \
 librsvg2-bin imagemagick default-jre-headless manticore python3-venv python3-pip openssl \
 && rm -rf /var/lib/apt/lists/*

RUN useradd se && groupadd committers && groupadd se-secrets \
 && usermod -aG committers,se-secrets se && usermod -aG se-secrets www-data
RUN mkdir -p /var/log/local/apache /run/php \
 && a2enmod headers expires ssl rewrite proxy proxy_fcgi xsendfile

# The upstream deploy script calls this root helper to fix file permissions. In this single-user
# container the files are already owned correctly, so it does nothing.
RUN mkdir -p /usr/local/libexec/standardebooks \
 && printf '#!/bin/sh\nexit 0\n' > /usr/local/libexec/standardebooks/fix-permissions \
 && chmod +x /usr/local/libexec/standardebooks/fix-permissions \
 && echo 'www-data ALL=(ALL) NOPASSWD: /usr/local/libexec/standardebooks/fix-permissions' > /etc/sudoers.d/se-fix-permissions \
 && echo 'se ALL=(ALL) NOPASSWD: /usr/local/libexec/standardebooks/fix-permissions' >> /etc/sudoers.d/se-fix-permissions

EXPOSE 443
COPY start.sh /start.sh
RUN chmod +x /start.sh
ENTRYPOINT ["/start.sh"]
