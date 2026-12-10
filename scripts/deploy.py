#!/usr/bin/env python3
"""PlatformCloud deployment: initialize middleware, publish configuration, deploy or roll back a release."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICES = ('identity', 'resource', 'support')
PORTS = dict(zip(SERVICES, (18084, 18085, 18086)))


def load_env(path):
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key] = value.strip().strip('"').strip("'")
    return values


def validate_release(release, complete=False):
    if release.get('schemaVersion') not in (1, 2) or not re.fullmatch(r'[0-9a-f]{40}', release.get('backendCommit', '')):
        raise ValueError('Release requires schemaVersion=1/2 and a full backend Git commit')
    images = release.get('images', {})
    if not images or not set(images) <= set(SERVICES):
        raise ValueError('Release must include known D service images')
    if (complete or release['schemaVersion'] == 1) and set(images) != set(SERVICES):
        raise ValueError('A complete release must include identity, resource and support images')
    for service, image in images.items():
        if not re.fullmatch(r'[A-Za-z0-9.:_/-]+@sha256:[0-9a-f]{64}', image):
            raise ValueError(f'{service}: use an immutable repository@sha256:digest image')
    if release['schemaVersion'] == 2:
        commits = release.get('serviceCommits', {})
        if set(commits) != set(images) or any(not re.fullmatch(r'[0-9a-f]{40}', value) for value in commits.values()):
            raise ValueError('Release requires a full Git commit for each service image')
    return release


def service_commits(release):
    return release.get('serviceCommits', {key: release['backendCommit'] for key in release['images']})


def merge_release(incoming, current):
    """部分发布保留未选服务的镜像和源码版本；首次部署必须包含所有 D 服务。"""
    validate_release(incoming)
    if current:
        validate_release(current, complete=True)
    elif set(incoming['images']) != set(SERVICES):
        raise ValueError('The first deployment must select all D services')
    return {**incoming, 'schemaVersion': 2,
            'images': {**(current['images'] if current else {}), **incoming['images']},
            'serviceCommits': {**(service_commits(current) if current else {}), **service_commits(incoming)}}


def validate_tested_release(release, tested):
    """生产发布必须与 Jenkins 从 TEST 读取的实际部署记录完全一致。"""
    validate_release(release, complete=True)
    validate_release(tested, complete=True)
    if (tested.get('environment') != 'test' or not tested.get('deployedAt')
            or tested['backendCommit'] != release['backendCommit'] or tested['images'] != release['images']
            or service_commits(tested) != service_commits(release)):
        raise ValueError('PROD release must match the currently deployed TEST commit and image digests')


def request(url, fields=None, method=None, headers=None):
    data = urllib.parse.urlencode(fields).encode() if fields is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers or {}), timeout=20) as response:
        return response.read().decode('utf-8')


def render_nacos(template, values):
    """发布时将地址与凭证渲染为字面值；Java 客户端只读取完整的 Nacos YAML。"""
    profile = template.stem.rsplit('-', 1)[1]
    service = template.name.removeprefix('platform-').split('-service-', 1)[0]
    if profile not in ('dev', 'prod') or service not in SERVICES:
        raise ValueError(f'Unknown Nacos application template: {template.name}')
    if profile == 'dev':
        address = values['NACOS_SERVER_ADDR']
        host = urllib.parse.urlparse(address if '://' in address else 'http://' + address).hostname
        host = values.get('SSH_HOST', host)
        db_address = f'{host}:13306'
    else:
        db_address = 'mysql:3306'
    replacements = {
        **values,
        'PLATFORM_DB_PASSWORD': values['MYSQL_ROOT_PASSWORD'],
        'JDBC_URL': f'jdbc:mysql://{db_address}/platform_{service}?useUnicode=true&characterEncoding=utf-8&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai',
    }

    def replace(match):
        key, default = match.group(1), match.group(2)
        value = replacements.get(key, default)
        if not value or value.startswith('change-me'):
            raise ValueError(f'Missing seed configuration value: {key}')
        return json.dumps(value, ensure_ascii=False)

    content = re.sub(r'\$\{([A-Z][A-Z0-9_]*)(?::([^}]*))?}', replace, template.read_text(encoding='utf-8'))
    if '${' in content:
        raise ValueError(f'Unresolved runtime variable in {template.name}')
    return content


class Platform:
    def __init__(self, environment, env_file=None):
        self.environment = environment
        self.env_file = Path(env_file) if env_file else ROOT / 'environments' / environment / '.env'
        self.values = load_env(self.env_file)
        self.values.update(ENVIRONMENT=environment, COMPOSE_PROJECT_NAME=f'platformcloud-{environment}')
        self.env = {**os.environ, **self.values}
        self.runtime = ROOT / '.runtime' / environment
        self.runtime.mkdir(parents=True, exist_ok=True)

    def compose(self, stack, *arguments, capture=False, extra=None):
        command = ['docker', 'compose', '--project-directory', str(ROOT), '--env-file', str(self.env_file),
                   '-p', f'platformcloud-{self.environment}', '-f', str(ROOT / f'docker-compose-{stack}.yml'), *arguments]
        return subprocess.run(command, env={**self.env, **(extra or {})}, check=True,
                              text=True, capture_output=capture).stdout

    def images_env(self, release):
        return {f'{key.upper()}_IMAGE': value for key, value in release['images'].items()}

    def health(self, release):
        env = self.images_env(release)
        deadline = time.monotonic() + 210
        while time.monotonic() < deadline:
            healthy = True
            for service in SERVICES:
                container = self.compose('app', 'ps', '-q', f'platform-{service}-service', capture=True, extra=env).strip()
                if not container:
                    healthy = False
                    break
                state = subprocess.check_output(['docker', 'inspect', container, '--format', '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}'], text=True).strip()
                if state != 'healthy':
                    healthy = False
                    break
            if healthy:
                for service in SERVICES:
                    # Network alias and port are identical across all three environments.
                    container = self.compose('app', 'ps', '-q', f'platform-{service}-service', capture=True, extra=env).strip()
                    running = subprocess.check_output(['docker', 'inspect', container, '--format', '{{.Config.Image}}'], text=True).strip()
                    if running != release['images'][service]:
                        raise RuntimeError(f'{service}: running image differs from release')
                return
            time.sleep(5)
        raise RuntimeError('Application health check did not pass within 210 seconds')

    def deploy(self, release_path, rollback=False):
        incoming = validate_release(json.loads(Path(release_path).read_text(encoding='utf-8')))
        current_path = self.runtime / 'current.json'
        previous = json.loads(current_path.read_text(encoding='utf-8')) if current_path.exists() else None
        if rollback and incoming.get('environment') != self.environment:
            raise ValueError('Rollback requires a previous release from this environment')
        if self.environment == 'prod' and not rollback:
            tested = json.loads((ROOT / '.runtime' / 'tested-release.json').read_text(encoding='utf-8'))
            validate_tested_release(incoming, tested)
        release = merge_release(incoming, previous)
        selected = [key for key in SERVICES if key in incoming['images']]
        containers = [f'platform-{key}-service' for key in selected]
        image_env = self.images_env(release)
        self.compose('app', 'config', '--quiet', extra=image_env)
        self.compose('app', 'pull', *containers, extra=image_env)
        try:
            self.compose('app', 'up', '-d', '--no-deps', *containers, extra=image_env)
            self.health(release)
        except (subprocess.CalledProcessError, RuntimeError):
            if previous:
                self.compose('app', 'up', '-d', '--no-deps', *containers, extra=self.images_env(previous))
                self.health(previous)
                print('Previous application images restored; database migrations are not reverted.', file=sys.stderr)
            raise
        if previous:
            (self.runtime / 'previous.json').write_text(json.dumps(previous, indent=2) + '\n', encoding='utf-8')
        release['updatedServices'] = selected
        release['environment'] = self.environment
        release['deployedAt'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        release['deployCommit'] = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
        current_path.write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
        history = self.runtime / 'history'
        history.mkdir(exist_ok=True)
        (history / (datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json')).write_text(current_path.read_text(encoding='utf-8'), encoding='utf-8')
        print(f'{self.environment}: deployed and verified {release["backendCommit"]}')

    def publish_nacos(self, override=False):
        seed_file = self.env_file.with_name('business.env')
        seed_values = {**self.values, **(load_env(seed_file) if seed_file.exists() else {})}
        base = self.values.get('NACOS_SERVER_ADDR', '127.0.0.1:8848')
        base = (base if '://' in base else 'http://' + base).rstrip('/')
        if not base.endswith('/nacos'):
            base += '/nacos'
        token = json.loads(request(base + '/v1/auth/login', {'username': self.values['NACOS_USERNAME'], 'password': self.values['NACOS_PASSWORD']}))['accessToken']
        for template in sorted((ROOT / 'nacos/configs').glob('*.yaml')):
            query_fields = {'dataId': template.name, 'group': 'DEFAULT_GROUP', 'tenant': self.values.get('NACOS_NAMESPACE', ''), 'accessToken': token}
            query = urllib.parse.urlencode(query_fields)
            if not override:
                try:
                    request(base + '/v1/cs/configs?' + query)
                    print(f'Kept existing Nacos configuration: {template.name}')
                    continue
                except urllib.error.HTTPError as error:
                    if error.code != 404:
                        raise
            content = render_nacos(template, seed_values)
            fields = {'dataId': template.name, 'group': 'DEFAULT_GROUP', 'tenant': self.values.get('NACOS_NAMESPACE', ''), 'type': 'yaml', 'content': content, 'accessToken': token}
            if request(base + '/v1/cs/configs', fields).strip() != 'true':
                raise RuntimeError(f'Nacos rejected {template.name}')
            query = urllib.parse.urlencode({key: value for key, value in fields.items() if key not in ('content', 'type')})
            # 首次发布后 Nacos 配置缓存异步刷新，短暂 404 不代表写入失败。
            actual = None
            for attempt in range(10):
                try:
                    actual = request(base + '/v1/cs/configs?' + query)
                except urllib.error.HTTPError as error:
                    if error.code != 404:
                        raise
                if actual == content:
                    break
                time.sleep(0.5)
            if actual != content:
                raise RuntimeError(f'Nacos read-back differs: {template.name}')
            print(f'Published and verified {template.name}')

    def bootstrap_databases(self):
        sql = ';\n'.join(f'CREATE DATABASE IF NOT EXISTS platform_{name} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci' for name in SERVICES) + ';\n'
        command = ['docker','compose','--env-file',str(self.env_file),'-p',f'platformcloud-{self.environment}','-f',str(ROOT/'docker-compose-middleware.yml'), 'exec','-T','mysql','sh','-c','exec mysql -uroot -p"$MYSQL_ROOT_PASSWORD"']
        subprocess.run(command, input=sql, text=True, env=self.env, check=True)
        print('Three service schemas exist; tables are managed by Flyway on application startup.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', action='version', version='Platform-Deploy 1.0')
    parser.add_argument('--env', choices=['dev','test','prod'], required=True)
    parser.add_argument('--env-file', help='Override environment file path')
    commands = parser.add_subparsers(dest='command', required=True)
    middleware = commands.add_parser('middleware-up', help='Initialize or update middleware, preserving data')
    middleware.add_argument('--build', action='store_true')
    commands.add_parser('database-init', help='Create the three service schemas')
    nacos = commands.add_parser('nacos-publish', help='Seed missing Nacos YAML; keep existing console edits')
    nacos.add_argument('--override', action='store_true', help='Explicitly replace existing Nacos configuration from seed templates')
    commands.add_parser('gateway-apply', help='Publish APISIX routes')
    deployment = commands.add_parser('deploy', help='Deploy an immutable backend release')
    deployment.add_argument('--release', required=True)
    validation = commands.add_parser('validate-release', help='Validate a release without changing servers')
    validation.add_argument('--release', required=True)
    validation.add_argument('--tested-release', help='TEST current release required for PROD')
    commands.add_parser('rollback', help='Deploy the recorded previous application release')
    commands.add_parser('status', help='Show the recorded current release')
    args = parser.parse_args()
    try:
        if args.command == 'validate-release':
            release = validate_release(json.loads(Path(args.release).read_text(encoding='utf-8')))
            if args.env == 'prod':
                if not args.tested_release:
                    raise ValueError('PROD requires the current TEST release record')
                validate_tested_release(release, json.loads(Path(args.tested_release).read_text(encoding='utf-8')))
            print(f'Validated {args.env} release: {release["backendCommit"]}')
            return
        platform = Platform(args.env, args.env_file)
        if args.command == 'middleware-up':
            platform.compose('middleware', 'config', '--quiet')
            platform.compose('middleware', 'up', '-d', *(['--build'] if args.build else []))
        elif args.command == 'database-init': platform.bootstrap_databases()
        elif args.command == 'nacos-publish': platform.publish_nacos(args.override)
        elif args.command == 'gateway-apply':
            subprocess.run([sys.executable,str(ROOT/'scripts/configure-apisix.py')],env={**platform.env,'APISIX_ADMIN_BASE':'http://127.0.0.1:19180/apisix/admin/routes'},check=True)
        elif args.command in ('deploy', 'rollback'):
            # 发布在 Linux 目标机执行，跨 Jenkins 和手工命令共用同一环境锁。
            import fcntl
            with (platform.runtime/'deployment.lock').open('w') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                platform.deploy(args.release if args.command == 'deploy' else platform.runtime/'previous.json', rollback=args.command == 'rollback')
        else: print((platform.runtime/'current.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Platform deployment failed: {error}\n')

if __name__ == '__main__':
    main()
