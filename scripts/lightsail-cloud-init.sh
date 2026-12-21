#!/bin/bash
# First-boot setup for the Lightsail server (Ubuntu 24.04). Passed as --user-data.
set -eux
export DEBIAN_FRONTEND=noninteractive

# 2 GB of swap so a memory spike does not kill the database.
if [ ! -f /swapfile ]; then
	fallocate -l 2G /swapfile
	chmod 600 /swapfile
	mkswap /swapfile
	swapon /swapfile
	echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

apt-get update
apt-get install -y docker.io docker-compose-v2 git unattended-upgrades
systemctl enable --now docker
usermod -aG docker ubuntu
mkdir -p /home/ubuntu/esahitya && chown ubuntu:ubuntu /home/ubuntu/esahitya
touch /var/lib/cloud/esahitya-init-done
