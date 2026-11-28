#!/usr/bin/env python3
"""Targeted AdGuard maintenance. Credentials arrive only through the environment."""

import argparse
import base64
import contextlib
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request


CONTAINER = 'adguardhome'
IMAGE = re.compile(r'adguard/adguardhome:v(\d+)\.(\d+)\.(\d+)@sha256:[0-9a-f]{64}')
SETTINGS = ('upstream_dns', 'bootstrap_dns', 'fallback_dns', 'upstream_mode',
            'cache_optimistic', 'ratelimit')


def run(*args, timeout=120):
    # Never print captured stderr: Docker config and HTTP errors can contain secrets.
    try:
        return subprocess.run(args, check=True, capture_output=True, text=True,
                              timeout=timeout).stdout.strip()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f'{args[0]} {args[1]} failed or timed out') from error


def api(port, path):
    token = base64.b64encode(
        (os.environ['ADGUARD_UPGRADE_USER'] + ':' +
         os.environ['ADGUARD_UPGRADE_PASSWORD']).encode()).decode()
    request = urllib.request.Request(f'http://127.0.0.1:{port}/control/{path}',
                                     headers={'Authorization': 'Basic ' + token})
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.load(response)


def snapshot(port):
    status = api(port, 'status')
    if not status['running']:
        raise RuntimeError('AdGuard reports DNS is not running')
    settings = api(port, 'dns_info')
    rewrites = api(port, 'rewrite/list')
    return {
        'version': status['version'],
        'protection_enabled': status['protection_enabled'],
        'settings': {key: settings.get(key) for key in SETTINGS},
        'rewrites': sorted((item['domain'], item['answer']) for item in rewrites),
    }


def probe(args):
    for name, expected in ((args.local_name, args.local_answer), ('example.com', None)):
        for transport in ((), ('+tcp',)):
            output = run('dig', '@127.0.0.1', '-p', str(args.dns_port), name, 'A',
                         '+short', '+time=2', '+tries=1', *transport, timeout=5)
            addresses = []
            for line in output.splitlines():
                with contextlib.suppress(ValueError):
                    addresses.append(str(ipaddress.IPv4Address(line)))
            if not addresses or (expected and expected not in addresses):
                raise RuntimeError(f'DNS probe failed for {name}')


def healthy(args, baseline, version):
    for attempt in range(15):
        try:
            current = snapshot(args.api_port)
            if current['version'] != version:
                raise RuntimeError('Unexpected running AdGuard version')
            for key in ('protection_enabled', 'settings', 'rewrites'):
                # JSON round-trip normalizes the stored tuple/list representation.
                if json.dumps(current[key], sort_keys=True) != json.dumps(baseline[key], sort_keys=True):
                    raise RuntimeError(f'AdGuard changed preserved {key}')
            probe(args)
            return
        except Exception:
            if attempt == 14:
                raise RuntimeError('AdGuard failed API, settings, rewrite or DNS verification') from None
            time.sleep(2)


def inspect():
    data = json.loads(run('docker', 'inspect', CONTAINER))[0]
    labels = data['Config']['Labels']
    if labels.get('com.docker.compose.service') != 'adguardhome':
        raise RuntimeError('Unexpected Compose service for adguardhome')
    mounts = data['Mounts']
    volumes = {}
    for short in ('conf', 'work'):
        matches = [m for m in mounts if m['Destination'] == f'/opt/adguardhome/{short}'
                   and m['Type'] == 'volume']
        if len(matches) != 1:
            raise RuntimeError('Expected existing named conf and work volumes')
        volumes[short] = matches[0]['Name']
    if len(mounts) != 2:
        raise RuntimeError('Additional mounts require review before isolated validation')
    removed = {'--host', '-h', '--port', '-p', '--no-mem-optimization', '--no-etc-hosts'}
    if any(arg.split('=')[0] in removed for arg in data['Args']):
        raise RuntimeError('Running container uses a removed AdGuard command-line option')
    return {
        'project': labels['com.docker.compose.project'],
        'image': data['Config']['Image'], 'image_id': data['Image'],
        'ports': data['HostConfig']['PortBindings'],
        'volumes': volumes, 'running': data['State']['Running'],
    }


def compose(args, project, *commands, override=None):
    prefix = ['docker', 'compose', '--project-directory', str(args.app_dir),
              '-p', project, '-f', str(args.app_dir / 'docker-compose.yml')]
    if override:
        prefix += ['-f', str(override)]
    return run(*prefix, *commands)


def replace_image(source, target):
    # Fail closed for unfamiliar YAML instead of rewriting unrelated services.
    section = re.search(r'(?ms)^  adguardhome:\s*\n.*?(?=^  [\w-]+:|^\S|\Z)', source)
    if not section:
        raise RuntimeError('Cannot locate the deployed AdGuard service')
    body, count = re.subn(r'(?m)^    image: [^\n]+$', '    image: ' + target, section[0])
    if count != 1:
        raise RuntimeError('Expected exactly one simple AdGuard image setting')
    return source[:section.start()] + body + source[section.end():]


def write_compose(path, text):
    original = path.stat()
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(text)
            stream.flush()
            os.fchmod(stream.fileno(), original.st_mode & 0o777)
            os.fchown(stream.fileno(), original.st_uid, original.st_gid)
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def helper(backup, metadata, command, readonly=False):
    mounts = []
    for short, volume in metadata['volumes'].items():
        mounts += ['--mount', f'type=volume,src={volume},dst=/{short}' +
                   (',readonly' if readonly else '')]
    return run('docker', 'run', '--rm', '--network', 'none', '--entrypoint', '/bin/sh',
               *mounts, '--mount', f'type=bind,src={backup},dst=/backup',
               metadata['image_id'], '-ec', command, timeout=600)


def archive_digest(backup):
    with (backup / 'volumes.tar').open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def environment_digest(app_dir):
    with (app_dir / '.env').open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rollback(args, backup):
    metadata = json.loads((backup / 'metadata.json').read_text())
    if metadata['app_dir'] != str(args.app_dir):
        raise RuntimeError('Backup belongs to a different application directory')
    exists = bool(run('docker', 'ps', '-a', '--filter', 'name=^/adguardhome$', '--format', '{{.ID}}'))
    if exists:
        current = inspect()
        for key in ('project', 'volumes'):
            if current[key] != metadata[key]:
                raise RuntimeError('Current container does not match the saved deployment')
        if current['image'] not in (metadata['image'], metadata['target_image']):
            raise RuntimeError('AdGuard image changed since this recovery point')
    deployed = args.app_dir / 'docker-compose.yml'
    if deployed.read_text() not in ((backup / 'original.yml').read_text(),
                                     (backup / 'target.yml').read_text()):
        raise RuntimeError('Compose has unrelated edits; refusing to overwrite them')
    if environment_digest(args.app_dir) != metadata['env_sha256']:
        raise RuntimeError('Deployment environment changed; review before rollback')
    if archive_digest(backup) != metadata['archive_sha256']:
        raise RuntimeError('Backup checksum mismatch; refusing rollback')
    run('docker', 'image', 'inspect', metadata['image_id'])
    print(f'Restoring both volumes from {backup}', flush=True)
    if exists:
        run('docker', 'stop', '--time', '10', CONTAINER)
    helper(backup, metadata,
           'for directory in /conf /work; do '
           'for entry in "$directory"/* "$directory"/.[!.]* "$directory"/..?*; do '
           'if [ -e "$entry" ] || [ -L "$entry" ]; then rm -rf "$entry"; fi; '
           'done; done; '
           'tar -xpf /backup/volumes.tar -C /')
    write_compose(deployed, (backup / 'original.yml').read_text())
    compose(args, metadata['project'], 'up', '-d', '--no-deps', '--no-build',
            '--pull', 'never', 'adguardhome', override=backup / 'rollback-image.yml')
    healthy(args, metadata['baseline'], metadata['baseline']['version'])
    (backup / 'ROLLED_BACK').touch()
    print('Original AdGuard image, data, settings and DNS verified', flush=True)


def upgrade(args):
    metadata = inspect()
    if not metadata['running']:
        raise RuntimeError('AdGuard must be running before an upgrade')
    baseline = snapshot(args.api_port)
    probe(args)
    model = json.loads(compose(args, metadata['project'], 'config', '--format', 'json'))
    service = model['services']['adguardhome']
    if (service.get('container_name') != CONTAINER or service.get('command') or
            service.get('entrypoint') or len(service['volumes']) != 2):
        raise RuntimeError('Custom AdGuard container settings require review')
    live_ports = sorted((key, p['HostPort'], p['HostIp'] or '0.0.0.0')
                        for key, bindings in metadata['ports'].items() for p in bindings)
    configured_ports = sorted((f'{p["target"]}/{p.get("protocol", "tcp")}', str(p['published']),
                               p.get('host_ip') or '0.0.0.0') for p in service['ports'])
    if configured_ports != live_ports:
        raise RuntimeError('Deployed Compose and running AdGuard have different port mappings')
    expected_mounts = {f'/opt/adguardhome/{k}': v for k, v in metadata['volumes'].items()}
    configured = {v['target']: model['volumes'][v['source']]['name']
                  for v in service['volumes'] if v['type'] == 'volume'}
    if service['image'] != metadata['image'] or configured != expected_mounts:
        raise RuntimeError('Deployed Compose and running AdGuard disagree; reconcile first')
    if args.target_image == metadata['image']:
        print('UNCHANGED: AdGuard already uses the repository image pin')
        return
    match = IMAGE.fullmatch(args.target_image)
    if not match or match.group(1, 2) != ('1', '0'):
        raise RuntimeError('This upgrade workflow supports digest-pinned AdGuard v1.0.x targets only')
    if not re.fullmatch(r'v(?:0\.107|1\.0)\.\d+', baseline['version']):
        raise RuntimeError('Expected an existing v0.107.x or v1.0.x deployment')
    target_version = 'v' + '.'.join(match.group(1, 2, 3))
    source_version = tuple(map(int, baseline['version'].lstrip('v').split('.')))
    if tuple(map(int, match.group(1, 2, 3))) < source_version:
        raise RuntimeError('Use the explicit rollback workflow for a downgrade')
    if args.mode == 'plan':
        print(f'PLAN: {baseline["version"]} -> {target_version}; isolated validation, '
              'stop AdGuard, archive conf/work, switch, verify; rollback on failure')
        return
    args.backup_root.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(args.backup_root, 0o700)
    with (args.backup_root / 'upgrade.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Recheck after acquiring the lock, before creating a new recovery point.
        if inspect() != metadata:
            raise RuntimeError('Deployment changed during preflight')
        backup = Path(tempfile.mkdtemp(prefix=time.strftime('%Y%m%dT%H%M%SZ-', time.gmtime()),
                                      dir=args.backup_root))
        print(f'Recovery artifacts: {backup}', flush=True)
        original = (args.app_dir / 'docker-compose.yml').read_text()
        env_digest = environment_digest(args.app_dir)
        candidate = replace_image(original, args.target_image)
        (backup / 'original.yml').write_text(original)
        (backup / 'target.yml').write_text(candidate)
        (backup / 'rollback-image.yml').write_text(
            'services:\n  adguardhome:\n    image: ' + metadata['image_id'] + '\n')
        run('docker', 'pull', args.target_image, timeout=600)
        # Retain the old image under a tag so routine dangling-image cleanup
        # cannot remove the image needed by this recovery point.
        run('docker', 'image', 'tag', metadata['image_id'], 'townhaus-adguard-rollback:' + backup.name)
        temporary = 'adguard-upgrade-check-' + backup.name.lower()
        stopped = False
        archived = False
        switched = False
        try:
            sizes = helper(backup, metadata, 'du -sk /conf /work', readonly=True)
            size = sum(int(line.split()[0]) * 1024 for line in sizes.splitlines())
            if shutil.disk_usage(backup).free < size * 3 + 256 * 1024 * 1024:
                raise RuntimeError('Insufficient free space for validation and recovery')
            for short in ('conf', 'work'):
                destination = backup / 'preflight' / short
                destination.mkdir(parents=True)
                run('docker', 'cp', f'{CONTAINER}:/opt/adguardhome/{short}/.', str(destination), timeout=600)
            if not (backup / 'preflight/conf/AdGuardHome.yaml').is_file():
                raise RuntimeError('Missing explicit AdGuard configuration; refusing first-launch validation')
            size = sum(p.stat().st_size for p in (backup / 'preflight').rglob('*') if p.is_file())
            if shutil.disk_usage(backup).free < size * 3 + 256 * 1024 * 1024:
                raise RuntimeError('Insufficient free space for volume backup and recovery')
            run('docker', 'run', '--rm', '--name', temporary, '--network', 'none',
                '--mount', f'type=bind,src={backup / "preflight/conf"},dst=/opt/adguardhome/conf',
                '--mount', f'type=bind,src={backup / "preflight/work"},dst=/opt/adguardhome/work',
                args.target_image, '--check-config', '-c', '/opt/adguardhome/conf/AdGuardHome.yaml',
                '-w', '/opt/adguardhome/work', timeout=60)
            shutil.rmtree(backup / 'preflight')
            if (args.app_dir / 'docker-compose.yml').read_text() != original:
                raise RuntimeError('Compose changed during validation')
            if environment_digest(args.app_dir) != env_digest:
                raise RuntimeError('Deployment environment changed during validation')
            stopped = True
            run('docker', 'stop', '--time', '10', CONTAINER)
            helper(backup, metadata, 'tar -cpf /backup/volumes.tar -C / conf work', readonly=True)
            helper(backup, metadata, 'tar -tf /backup/volumes.tar >/dev/null', readonly=True)
            metadata.update(app_dir=str(args.app_dir), baseline=baseline,
                            target_image=args.target_image,
                            env_sha256=env_digest,
                            archive_sha256=archive_digest(backup))
            (backup / 'metadata.json').write_text(json.dumps(metadata, indent=2))
            archived = True
            write_compose(args.app_dir / 'docker-compose.yml', candidate)
            switched = True
            compose(args, metadata['project'], 'up', '-d', '--no-deps', '--no-build',
                    '--pull', 'never', 'adguardhome')
            healthy(args, baseline, target_version)
            (backup / 'COMPLETE').touch()
            print('CHANGED: AdGuard upgraded; image, API, settings, rewrites and TCP/UDP DNS verified')
        except Exception:
            if switched and archived:
                print('Upgrade failed; attempting automatic rollback', flush=True)
                rollback(args, backup)
            elif stopped:
                run('docker', 'start', CONTAINER)
                healthy(args, baseline, baseline['version'])
                print('Original AdGuard restarted after backup/preparation failure', flush=True)
            raise
        finally:
            with contextlib.suppress(RuntimeError):
                run('docker', 'rm', '-f', temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app-dir', type=Path, required=True)
    parser.add_argument('--target-image', required=True)
    parser.add_argument('--backup-root', type=Path, default=Path('/var/backups/adguard'))
    parser.add_argument('--mode', choices=['plan', 'upgrade', 'rollback'], required=True)
    parser.add_argument('--backup', type=Path)
    parser.add_argument('--api-port', type=int, default=3080)
    parser.add_argument('--dns-port', type=int, default=53)
    parser.add_argument('--local-name', default='groovenet.home.arpa')
    parser.add_argument('--local-answer', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.app_dir = args.app_dir.resolve(strict=True)
    if args.mode == 'rollback':
        if not args.backup:
            parser.error('--backup is required for rollback')
        backup = args.backup.resolve(strict=True)
        with (backup.parent / 'upgrade.lock').open('w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rollback(args, backup)
    else:
        upgrade(args)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
