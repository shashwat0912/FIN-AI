"""Own the disposable local stack, fixture secrets, and scoped cleanup."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import ssl
import subprocess
import tarfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from common import BENCH, ROOT, dump, out, run

IMAGE_ROOTS = {
    'backend': ('backend/Dockerfile', 'backend'),
    'frontend': ('Dockerfile.frontend', '.'),
    'agent': ('agent-service/Dockerfile', 'agent-service'),
}
SUPPORT_IMAGES = ('postgres:15-alpine', 'redis:7-alpine', 'nginx:alpine')


def token(key, account):
    def encode(value):
        return base64.urlsafe_b64encode(value).rstrip(b'=')

    now = int(time.time())
    header = encode(b'{"alg":"HS256","typ":"JWT"}')
    payload = encode(json.dumps({'userId': f'bench-user-{account}', 'email': f'bench-{account}@example.invalid',
                                 'role': 'USER', 'iat': now, 'exp': now + 900}).encode())
    message = header + b'.' + payload
    return (message + b'.' + encode(hmac.digest(key.encode(), message, hashlib.sha256))).decode()


def proxy_config(resolver, backend, frontend=None, agent=None):
    app = ''
    if frontend:
        app += f'location / {{ set $frontend {frontend}; proxy_pass http://$frontend; }}\n'
    if agent:
        app += (f'location /agent/ {{ set $agent {agent}; rewrite ^/agent(/.*)$ $1 break; '
                'proxy_pass http://$agent; }\n')
    return f"""
server {{
  listen 8443 ssl;
  ssl_certificate /bench/tls.crt;
  ssl_certificate_key /bench/tls.key;
  resolver {resolver} valid=2s ipv6=off;
  access_log off;
  proxy_set_header X-Forwarded-For $remote_addr;
  proxy_set_header X-Forwarded-Proto $scheme;
  proxy_set_header Host $host;
  proxy_connect_timeout 1s;
  set $backend {backend};
  location /api/ {{ proxy_pass http://$backend; }}
  location = /readyz {{ proxy_pass http://$backend; }}
  location = /livez {{ proxy_pass http://$backend; }}
  {app}
}}
"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Fixture:
    def __init__(self, private):
        self.private = private
        self.key = secrets.token_hex(48)
        self.db_password = secrets.token_hex(24)
        self.redis_password = secrets.token_hex(24)
        self.operator = secrets.token_hex(32)
        self.backend = {
            'NODE_ENV': 'production', 'PORT': '3000', 'API_VERSION': 'v1',
            'DATABASE_URL': f'postgresql://bench:{self.db_password}@postgres:5432/financebench?schema=public',
            'REDIS_URL': f'redis://:{self.redis_password}@redis:6379',
            'JWT_SECRET': self.key, 'JWT_REFRESH_SECRET': secrets.token_hex(48),
            'CSRF_SECRET': secrets.token_hex(48), 'SECURITY_STATE_HMAC_SECRET': secrets.token_hex(48),
            'CORS_ORIGIN': 'https://127.0.0.1', 'AI_PROVIDER': 'local', 'EMBEDDING_PROVIDER': 'local',
            'ADVISOR_PROVIDER': 'mock', 'ADVISOR_TELEMETRY': 'none', 'LOG_LEVEL': 'info',
        }
        config = private / 'tls.cnf'
        config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n'
                          '[dn]\nCN=FIN-AI local benchmark\n[ext]\nsubjectAltName=IP:127.0.0.1,DNS:proxy\nbasicConstraints=critical,CA:TRUE\n')
        run(['openssl', 'req', '-new', '-x509', '-nodes', '-newkey', 'rsa:2048', '-days', '1',
             '-config', config, '-keyout', private / 'tls.key', '-out', private / 'tls.crt'])
        self.cert = private / 'tls.crt'
        tls = ssl.create_default_context(cafile=str(self.cert))
        self.client = build_opener(ProxyHandler({}), HTTPSHandler(context=tls), NoRedirect())
        self.url = None
        self.csrf = None

    def request(self, path, *, account=None, auth=None, method='GET', payload=None, csrf=True, timeout=2):
        if not self.url or not self.url.startswith('https://127.0.0.1:') or not path.startswith('/'):
            raise RuntimeError('The HTTP client requires the run-owned loopback endpoint')
        headers = {'Content-Type': 'application/json'}
        if account is not None or auth:
            headers['Authorization'] = 'Bearer ' + (auth or token(self.key, account))
        if csrf and self.csrf:
            headers['X-CSRF-Token'] = self.csrf
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.url + path, data=body, headers=headers, method=method)
        try:
            with self.client.open(req, timeout=timeout) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()
        except (URLError, TimeoutError, ConnectionError):
            return 0, b''

    def set_csrf(self):
        code, body = self.request('/api/v1/csrf-token')
        if code != 200:
            raise RuntimeError(f'CSRF bootstrap returned HTTP {code}')
        self.csrf = json.loads(body)['data']['token']

    def k6_config(self, accounts, asset=None):
        dest = self.private / 'fixture.json'
        dump(dest, {'url': 'https://proxy:8443', 'key': self.key, 'accounts': accounts, 'csrf': self.csrf,
                    'operator': self.operator, 'asset': asset})
        return dest


class Images:
    def __init__(self, tag, guard, private):
        self.tag = tag
        self.guard = guard
        self.refs = []
        self.source = private / "source"

    def ref(self, service):
        return f'finai-bench/{service}:{self.tag}'

    def build(self, services):
        self.source.mkdir()
        archive = self.source.parent / "source.tar"
        with archive.open("wb") as stream:
            subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, stdout=stream, check=True, timeout=60)
        with tarfile.open(archive) as stream:
            stream.extractall(self.source, filter="data")
        archive.unlink()
        for service in services:
            dockerfile, context = IMAGE_ROOTS[service]
            ref = self.ref(service)
            self.refs.append(ref)
            run(['docker', 'build', '--label', 'finai.bench=' + self.tag,
                 '-f', self.source / dockerfile, '-t', ref, self.source / context], guard=self.guard, timeout=1200)
        return {service: out('docker', 'image', 'inspect', '--format', '{{.Id}}', self.ref(service))
                for service in services}

    def close(self):
        existing = [ref for ref in self.refs if
                    run(['docker', 'image', 'inspect', ref], check=False).returncode == 0]
        if existing:
            return run(['docker', 'image', 'rm', *existing], timeout=60, check=False).returncode == 0
        return True


SQL_CMD = ['psql', '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-U', 'bench', '-d', 'financebench']


class Compose:
    def __init__(self, name, fixture, guard):
        self.name, self.fixture, self.guard = name, fixture, guard
        self.owned = False
        config = fixture.private / 'backend.env'
        config.write_text(''.join(f'{key}={value}\n' for key, value in fixture.backend.items()))
        (fixture.private / 'default.conf').write_text(proxy_config(
            '127.0.0.11', 'backend:3000', 'frontend:80', 'agent:8000'))
        self.env = os.environ | {
            'FINAI_TAG': name, 'FINAI_DB_PASSWORD': fixture.db_password, 'FINAI_PROXY_DIR': str(fixture.private),
            'FINAI_REDIS_PASSWORD': fixture.redis_password, 'FINAI_BACKEND_ENV': str(config),
            'FINAI_OPERATOR_TOKEN': fixture.operator,
        }

    def invoke(self, *args, **kwargs):
        return run(['docker', 'compose', '--env-file', '/dev/null', '-p', self.name, '-f', BENCH / 'containers/compose.yaml', *args],
                   env=self.env, **kwargs)

    def initialize(self):
        present = out('docker', 'ps', '-aq', '--filter', f'label=com.docker.compose.project={self.name}')
        if present:
            raise RuntimeError('The run-owned Docker project already exists')
        self.owned = True
        self.invoke('up', '-d', '--wait', '--wait-timeout', '75', 'postgres', 'redis',
                    timeout=120, guard=self.guard)
        self.guard.anchor = self.invoke('ps', '-q', 'redis').stdout.strip()
        self.versions = {
            'postgres': self.invoke('exec', '-T', 'postgres', 'postgres', '--version').stdout.strip(),
            'redis': self.invoke('exec', '-T', 'redis', 'redis-server', '--version').stdout.strip(),
        }
        self.invoke('run', '--rm', '--no-deps', 'backend', 'node', 'node_modules/prisma/build/index.js',
                    'migrate', 'deploy', timeout=100, guard=self.guard)
        self.start('proxy')
        port = self.invoke('port', 'proxy', '8443').stdout.strip().rsplit(':', 1)[-1]
        self.fixture.url = f'https://127.0.0.1:{int(port)}'

    def start(self, service):
        self.invoke('up', '-d', '--no-deps', service, timeout=110, guard=self.guard)
        return self.invoke('ps', '-q', service).stdout.strip()

    def stop(self, service):
        self.invoke('rm', '-sf', service, timeout=35)

    def sql(self, statement):
        return self.invoke('exec', '-T', 'postgres', *SQL_CMD, data=statement,
                           timeout=35, guard=self.guard).stdout.strip()

    def reset_redis(self):
        self.invoke('exec', '-T', 'redis', 'redis-cli', 'FLUSHDB', timeout=8, guard=self.guard)

    def resource_sample(self, *, generator_cgroup=False):
        rows = self.invoke('ps', '-aq', timeout=10, check=False).stdout.splitlines()
        generator = out('docker', 'ps', '-q', '--filter', f'label=finai.bench.generator={self.name}',
                        timeout=8, check=False).splitlines()
        info = {'containers': docker_stats(rows + generator)}
        if rows:
            postgres = self.invoke('exec', '-T', 'postgres', *SQL_CMD, data=DB_SAMPLE,
                                   timeout=8, check=False)
            if postgres.returncode == 0 and postgres.stdout.strip():
                info['postgres'] = json.loads(postgres.stdout)
            redis = self.invoke('exec', '-T', 'redis', 'redis-cli', '--raw', 'INFO',
                                timeout=8, check=False)
            info['redis'] = redis_metrics(redis.stdout)
            backend = self.invoke('ps', '-q', 'backend', timeout=8, check=False).stdout.strip()
            if backend:
                info['backend_cgroup'] = cgroup(backend)
        if generator_cgroup and generator:
            info['generator_cgroup'] = cgroup(generator[0])
        return info

    def hosted_resource_sample(self):
        return self.resource_sample(generator_cgroup=True)

    def close(self):
        self.guard.extra = self.guard.anchor = None
        if self.owned:
            remove_generator(self.name)
            result = self.invoke('down', '--volumes', '--remove-orphans', timeout=70, check=False)
            left = out('docker', 'ps', '-aq', '--filter', f'label=com.docker.compose.project={self.name}')
            return result.returncode == 0 and not left
        return True


DB_SAMPLE = """
SELECT json_build_object(
  'max_connections', current_setting('max_connections')::int,
  'connections', (SELECT count(*) FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()),
  'active_benchmark_connections', (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()
    AND state='active' AND pid<>pg_backend_pid()),
  'waits', (SELECT coalesce(json_object_agg(wait_event_type, n), '{}'::json) FROM
    (SELECT wait_event_type, count(*) AS n FROM pg_stat_activity
     WHERE wait_event_type IS NOT NULL AND datname=current_database() AND pid<>pg_backend_pid()
     GROUP BY wait_event_type) AS waits),
  'db', (SELECT json_build_object('commits', xact_commit, 'rollbacks', xact_rollback,
            'block_reads', blks_read, 'block_hits', blks_hit, 'temp_bytes', temp_bytes,
            'block_read_ms', blk_read_time, 'block_write_ms', blk_write_time)
         FROM pg_stat_database WHERE datname=current_database())
);
"""


def redis_metrics(raw):
    server_fields = {'used_memory', 'used_memory_peak', 'instantaneous_ops_per_sec',
                     'total_commands_processed', 'rejected_connections', 'blocked_clients',
                     'evicted_keys', 'keyspace_hits', 'keyspace_misses'}
    stats = {}
    for line in raw.splitlines():
        key, sep, value = line.partition(':')
        if sep and key in server_fields:
            stats[key] = int(value)
        elif sep and (key.startswith('cmdstat_') or key.startswith('latency_percentiles_usec_')):
            stats[key] = {name: float(n) for name, n in (pair.split('=') for pair in value.split(','))}
    return stats


def docker_stats(ids):
    if not ids:
        return []
    stats = out('docker', 'stats', '--no-stream', '--format', '{{json .}}', *ids,
                timeout=12, check=False)
    states = out('docker', 'inspect', '--format', '{{.Id}} {{.State.OOMKilled}} {{.RestartCount}}',
                 *ids, timeout=10, check=False)
    by_id = {row.split()[0][:12]: row.split()[1:] for row in states.splitlines() if row.strip()}
    rows, running = [], set()
    for line in stats.splitlines():
        row = json.loads(line)
        identifier = row['ID'][:12]
        running.add(identifier)
        oom, restarts = by_id.get(identifier, ('false', '0'))
        rows.append({'name': row['Name'], 'cpu_percent': row['CPUPerc'],
                     'memory': row['MemUsage'], 'memory_percent': row['MemPerc'],
                     'oom_killed': oom == 'true', 'restart_count': int(restarts)})
    for identifier, (oom, restarts) in by_id.items():
        if oom == 'true' and identifier not in running:
            rows.append({'name': 'stopped_benchmark_container', 'oom_killed': True,
                         'restart_count': int(restarts)})
    return rows


def cgroup(container):
    result = out('docker', 'exec', container, 'cat', '/sys/fs/cgroup/cpu.stat',
                 '/sys/fs/cgroup/memory.events', timeout=8, check=False)
    counts = {name: int(count) for name, count in (line.split() for line in result.splitlines())}
    peak = out('docker', 'exec', container, 'cat', '/sys/fs/cgroup/memory.peak', timeout=8, check=False)
    if peak.isdigit():
        counts['memory_peak_bytes_since_start'] = int(peak)
    return counts


def remove_generator(project):
    ids = out('docker', 'ps', '-aq', '--filter', f'label=finai.bench.generator={project}')
    if ids:
        run(['docker', 'rm', '-f', *ids.splitlines()], timeout=30)
