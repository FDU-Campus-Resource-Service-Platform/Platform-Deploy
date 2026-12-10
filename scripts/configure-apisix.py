"""创建当前环境的 Nacos 服务路由；个人实例隔离仅用于 DEV。"""

import json
import os
import sys
import time
from pathlib import Path
import urllib.error
import urllib.request

ADMIN_BASE = os.environ.get(
    "APISIX_ADMIN_BASE", "http://127.0.0.1:19180/apisix/admin/routes"
)
ADMIN_KEY = os.environ["APISIX_ADMIN_KEY"]
ISOLATION_SCRIPT = Path(__file__).resolve().parents[1] / "middleware" / "apisix" / "developer-isolation.lua"
DEVELOPER_ISOLATION_FUNCTION = ISOLATION_SCRIPT.read_text(encoding="utf-8")

HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "X-API-KEY": ADMIN_KEY,
}

ENVIRONMENT = os.environ.get('ENVIRONMENT', 'dev')
ROUTES = (
    (f"{ENVIRONMENT}-platform-seat-service", ("/api/seat/*",), "platform-seat-service"),
    (
        f"{ENVIRONMENT}-platform-classroom-service",
        ("/api/classroom/*",),
        "platform-classroom-service",
    ),
    (
        f"{ENVIRONMENT}-platform-maintenance-service",
        ("/api/maintenance/*",),
        "platform-maintenance-service",
    ),
    (
        f"{ENVIRONMENT}-platform-identity-service",
        ("/api/identity/*",),
        "platform-identity-service",
    ),
    (
        f"{ENVIRONMENT}-platform-resource-service",
        ("/api/resources/*",),
        "platform-resource-service",
    ),
    (
        f"{ENVIRONMENT}-platform-support-service",
        ("/api/support/*",),
        "platform-support-service",
    ),
)
MANAGED_ROUTE_IDS = {route_id for route_id, _, _ in ROUTES}


def request_route(route_id: str, paths: tuple[str, ...], service: str) -> None:
    body = {
        "name": route_id,
        "uris": list(paths),
        "upstream": {
            "type": "roundrobin",
            "scheme": "http",
            "discovery_type": "nacos",
            "service_name": service,
            "pass_host": "pass",
            "timeout": {"connect": 3, "send": 10, "read": 10},
        },
        "plugins": {
            "serverless-pre-function": {
                "phase": "rewrite",
                "functions": [DEVELOPER_ISOLATION_FUNCTION],
            },
        },
    }
    if os.environ.get("DEVELOPER_ISOLATION_ENABLED", "false") != "true":
        body.pop("plugins", None)
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        f"{ADMIN_BASE}/{route_id}",
        data=payload,
        headers=HEADERS,
        method="PUT",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        if response.status not in (200, 201):
            raise RuntimeError(f"APISIX rejected route {route_id}: HTTP {response.status}")

    config_request = urllib.request.Request(
        f"{ADMIN_BASE}/{route_id}", headers={"X-API-KEY": ADMIN_KEY}, method="GET"
    )
    with urllib.request.urlopen(config_request, timeout=10) as response:
        actual = json.loads(response.read().decode("utf-8"))
    route_value = actual.get("value", actual)
    function = route_value.get("plugins", {}).get("serverless-pre-function", {})
    configured_functions = function.get("functions", [])
    if os.environ.get("DEVELOPER_ISOLATION_ENABLED") == "true" and not any("DeveloperIsolation" in item for item in configured_functions):
        raise RuntimeError(f"APISIX route {route_id} did not retain developer isolation plugin")


def main() -> int:
    for attempt in range(30):
        try:
            for route_id, paths, service in ROUTES:
                request_route(route_id, paths, service)
            if os.environ.get('ENVIRONMENT') == 'dev':
                body = {
                    'name': 'platform-jenkins', 'uris': ['/jenkins', '/jenkins/*'], 'priority': 100,
                    'plugins': {'serverless-pre-function': {'phase': 'rewrite', 'functions': [
                        'return function(conf, ctx) local core=require("apisix.core"); core.request.set_header(ctx,"X-Forwarded-Port","80"); core.request.set_header(ctx,"X-Forwarded-Proto","http"); end'
                    ]}},
                    'upstream': {'type': 'roundrobin', 'nodes': {'jenkins:8080': 1},
                                 'timeout': {'connect': 5, 'send': 120, 'read': 120}},
                }
                request = urllib.request.Request(f'{ADMIN_BASE}/platform-jenkins',
                    data=json.dumps(body).encode(), headers=HEADERS, method='PUT')
                with urllib.request.urlopen(request, timeout=10) as response:
                    if response.status not in (200, 201):
                        raise RuntimeError('APISIX rejected Jenkins route')
            print(f"Configured and verified {len(ROUTES)} {ENVIRONMENT} APISIX routes; developer isolation: {os.environ.get('DEVELOPER_ISOLATION_ENABLED', 'false')}.")
            return 0
        except (OSError, urllib.error.URLError, urllib.error.HTTPError) as error:
            if attempt == 29:
                print(f"Could not configure APISIX routes: {error}", file=sys.stderr)
                return 1
            time.sleep(2)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
