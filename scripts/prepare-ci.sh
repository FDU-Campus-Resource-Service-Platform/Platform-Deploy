#!/usr/bin/env bash
# 在 DEV 安装 Jenkins / registry，所有凭证与私钥保存在 /etc/platformcloud。
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
[[ $EUID -eq 0 ]]
env_file=/etc/platformcloud/ci.env
[[ -r "$env_file" ]] || { echo 'Copy ci/env.example to /etc/platformcloud/ci.env and set actual values.' >&2; exit 1; }
set -a
source "$env_file"
set +a
mkdir -p /etc/platformcloud/registry-auth /etc/platformcloud/ci /srv/platformcloud/ci/registry /srv/platformcloud/ci/jenkins/.m2
if [[ ! -f /etc/platformcloud/registry-auth/ca.crt ]]; then
  openssl req -x509 -newkey rsa:3072 -nodes -keyout /etc/platformcloud/registry-auth/ca.key -out /etc/platformcloud/registry-auth/ca.crt -days 365 -subj '/CN=PlatformCloud Registry CA'
  openssl req -newkey rsa:3072 -nodes -keyout /etc/platformcloud/registry-auth/registry.key -out /etc/platformcloud/registry-auth/registry.csr -subj '/CN=registry.113.44.243.40.sslip.io'
  printf '%s\n' 'subjectAltName=IP:113.44.243.40,DNS:registry.113.44.243.40.sslip.io' 'extendedKeyUsage=serverAuth' > /etc/platformcloud/registry-auth/extensions.cnf
  openssl x509 -req -in /etc/platformcloud/registry-auth/registry.csr -CA /etc/platformcloud/registry-auth/ca.crt -CAkey /etc/platformcloud/registry-auth/ca.key -CAcreateserial -out /etc/platformcloud/registry-auth/registry.crt -days 365 -extfile /etc/platformcloud/registry-auth/extensions.cnf
fi
python3 - <<'PY'
import crypt, os
from pathlib import Path
password = crypt.crypt(os.environ['REGISTRY_PASSWORD'], crypt.mksalt(crypt.METHOD_BLOWFISH))
Path('/etc/platformcloud/registry-auth/htpasswd').write_text(os.environ['REGISTRY_USER'] + ':' + password + '\n')
PY
mkdir -p /etc/docker/certs.d/registry.113.44.243.40.sslip.io:15000
cp /etc/platformcloud/registry-auth/ca.crt /etc/docker/certs.d/registry.113.44.243.40.sslip.io:15000/ca.crt
grep -q 'registry.113.44.243.40.sslip.io' /etc/hosts || printf '%s\n' '127.0.0.1 registry.113.44.243.40.sslip.io' >> /etc/hosts
for environment in dev test prod; do
  if [[ ! -f /etc/platformcloud/ci/$environment.key ]]; then
    ssh-keygen -q -t ed25519 -N '' -f /etc/platformcloud/ci/$environment.key
  fi
  chmod 600 /etc/platformcloud/ci/$environment.key
done
mkdir -p /root/.ssh
touch /root/.ssh/authorized_keys
grep -qF "$(cat /etc/platformcloud/ci/dev.key.pub)" /root/.ssh/authorized_keys || cat /etc/platformcloud/ci/dev.key.pub >> /root/.ssh/authorized_keys
# 取本机可信主机公钥，避免依赖服务器公网回环 SSH。
dev_host_key="$(awk '{print "113.44.243.40 " $0}' /etc/ssh/ssh_host_ed25519_key.pub)"
touch /etc/platformcloud/ci/known_hosts
grep -qF "$dev_host_key" /etc/platformcloud/ci/known_hosts || printf '%s\n' "$dev_host_key" >> /etc/platformcloud/ci/known_hosts
chmod 600 /etc/platformcloud/ci/dev.key /etc/platformcloud/registry-auth/*.key /etc/platformcloud/registry-auth/htpasswd "$env_file"
docker compose --env-file "$env_file" -p platformcloud-ci -f "$root/docker-compose-ci.yml" up -d --build
echo 'Jenkins and authenticated HTTPS registry started; apply DEV gateway route next.'
