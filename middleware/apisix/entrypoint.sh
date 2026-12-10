#!/bin/sh
set -eu
CONFIG=/usr/local/apisix/conf/config.yaml
for name in APISIX_ETCD_PASSWORD APISIX_ADMIN_KEY NACOS_USERNAME NACOS_PASSWORD; do
  eval "value=\${${name}:-}"
  if [ -z "${value}" ]; then echo "Missing APISIX setting ${name}." >&2; exit 1; fi
done
cp /opt/platformcloud/config.yaml.template "${CONFIG}"
for name in APISIX_ETCD_PASSWORD APISIX_ADMIN_KEY NACOS_USERNAME NACOS_PASSWORD; do
  eval "value=\${${name}}"
  escaped="$(printf '%s' "${value}" | sed 's/[\\\\&|]/\\\\&/g')"
  sed -i "s|@@${name}@@|${escaped}|g" "${CONFIG}"
done
exec /opt/platformcloud/docker-entrypoint.sh docker-start
