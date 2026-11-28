#!/usr/bin/env python3
"""Exercise real upgrade orchestration with fake Docker/API/DNS, no live services."""

import argparse
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import os
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('upgrade', ROOT / 'ansible/files/upgrade-adguard.py')
UPGRADE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPGRADE)
OLD = 'adguard/adguardhome:v0.107.80@sha256:' + '1' * 64
TARGET = 'adguard/adguardhome:v1.0.0@sha256:' + '2' * 64
OLD_ID = 'sha256:' + '3' * 64
BASELINE = {'version': 'v0.107.80', 'protection_enabled': True,
            'settings': {'upstream_mode': 'parallel'},
            'rewrites': [('groovenet.home.arpa', '192.168.2.151')]}


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='adguard-upgrade-test-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.app = self.root / 'app'
        self.app.mkdir()
        self.original = ('services:\n  caddy:\n    image: caddy:unchanged\n'
                         f'  adguardhome:\n    image: {OLD}\n    container_name: adguardhome\n'
                         '  immich:\n    image: immich:unchanged\nvolumes:\n  adguard_conf:\n  adguard_work:\n')
        self.compose = self.app / 'docker-compose.yml'
        self.compose.write_text(self.original)
        (self.app / '.env').write_text('ADGUARD_DNS_PORT=53\n')
        self.paths = {}
        for short in ('conf', 'work'):
            self.paths[short] = self.root / short
            self.paths[short].mkdir()
            (self.paths[short] / 'data').write_text('original-' + short)
        (self.paths['conf'] / 'AdGuardHome.yaml').write_text('schema_version: 32\n')
        self.calls = []
        self.mode = 'success'
        self.image = OLD
        self.running = True
        self.exists = True
        self.args = argparse.Namespace(app_dir=self.app, target_image=TARGET,
                                       backup_root=self.root / 'backups', mode='upgrade',
                                       api_port=3080, dns_port=53,
                                       local_name='groovenet.home.arpa', local_answer='192.168.2.151')
        self.addCleanup(patch.stopall)
        patch.object(UPGRADE, 'run', self.run_command).start()
        patch.object(UPGRADE, 'snapshot', self.snapshot).start()
        patch.object(UPGRADE.time, 'sleep', lambda _: None).start()
        patch.object(UPGRADE, 'print', lambda *args, **kwargs: None, create=True).start()

    def snapshot(self, port):
        self.assertTrue(self.running)
        result = copy.deepcopy(BASELINE)
        if self.image == TARGET:
            result['version'] = 'v1.0.0'
            if self.mode in ('api-fail', 'restore-fail'):
                raise RuntimeError('unavailable')
            if self.mode == 'settings-fail':
                result['settings']['upstream_mode'] = 'load_balance'
        return result

    def run_command(self, *args, **kwargs):
        self.calls.append(args)
        if args[0] == 'dig':
            if self.mode == 'baseline-dns-fail' or (self.mode == 'dns-fail' and self.image == TARGET):
                return ''
            return '192.168.2.151' if 'groovenet.home.arpa' in args else '93.184.216.34'
        self.assertEqual(args[0], 'docker')
        if args[1] == 'inspect':
            if not self.exists:
                raise RuntimeError('container missing')
            return json.dumps([{
                'Config': {'Image': self.image, 'Labels': {
                    'com.docker.compose.project': 'townhaus-caddy',
                    'com.docker.compose.service': 'adguardhome'}},
                'Image': OLD_ID, 'State': {'Running': self.running}, 'Args': ['--no-check-update'],
                'HostConfig': {'PortBindings': {'53/udp': [{'HostPort': '53', 'HostIp': ''}]}},
                'Mounts': [{'Type': 'volume', 'Name': 'townhaus-caddy_adguard_' + short,
                            'Destination': '/opt/adguardhome/' + short} for short in ('conf', 'work')],
            }])
        if args[1] == 'ps':
            return 'container-id' if self.exists else ''
        if args[1] == 'compose':
            if 'config' in args:
                return json.dumps({'services': {'adguardhome': {'image': self.image,
                    'container_name': 'adguardhome',
                    'ports': [{'target': 53, 'published': '53', 'protocol': 'udp'}], 'volumes': [
                    {'type': 'volume', 'source': 'adguard_' + short,
                     'target': '/opt/adguardhome/' + short} for short in ('conf', 'work')]}},
                    'volumes': {'adguard_' + short: {'name': 'townhaus-caddy_adguard_' + short}
                                for short in ('conf', 'work')}})
            self.assertEqual(args[-1], 'adguardhome')
            self.assertIn('--no-deps', args)
            self.assertIn('--pull', args)
            reverting = any(str(arg).endswith('rollback-image.yml') for arg in args)
            if not reverting and self.mode == 'cutover-fail':
                self.exists = False
                raise RuntimeError('recreate failed after removing old container')
            self.image = OLD if reverting else TARGET
            self.running = self.exists = True
            if not reverting:
                for short in ('conf', 'work'):
                    (self.paths[short] / 'data').write_text('new-' + short)
            return ''
        if args[1] == 'cp':
            short = args[2].split('/')[-2]
            shutil.copytree(self.paths[short], args[3], dirs_exist_ok=True)
            if self.mode == 'concurrent-edit':
                self.compose.write_text(self.original + '# unrelated edit\n')
            return ''
        if args[1] == 'stop':
            self.assertEqual(args[-1], 'adguardhome')
            self.running = False
            return ''
        if args[1] == 'start':
            self.running = True
            return ''
        if args[1] == 'run':
            if '--check-config' in args:
                self.assertTrue(self.running)
                self.assertIn('--network', args)
                self.assertIn('none', args)
                self.assertIn('/opt/adguardhome/conf/AdGuardHome.yaml', args)
                self.assertFalse(any('type=volume' in str(arg) for arg in args))
                if self.mode == 'config-fail':
                    raise RuntimeError('configuration rejected')
                return ''
            mounts = [arg for arg in args if str(arg).startswith('type=bind,src=')]
            backup = Path(mounts[0].split('src=')[1].split(',')[0])
            script = args[-1]
            if script.startswith('du '):
                return '1 /conf\n1 /work'
            if script.startswith('tar -cpf'):
                self.assertFalse(self.running)
                if self.mode == 'backup-fail':
                    raise RuntimeError('archive failed')
                with tarfile.open(backup / 'volumes.tar', 'w') as archive:
                    for short, path in self.paths.items():
                        archive.add(path, arcname=short)
            elif script.startswith('for directory '):
                self.assertFalse(self.running)
                if self.mode == 'restore-fail':
                    raise RuntimeError('restore failed')
                for short in ('conf', 'work'):
                    shutil.rmtree(self.paths[short])
                with tarfile.open(backup / 'volumes.tar') as archive:
                    archive.extractall(self.root, filter='data')
            return ''
        return ''

    def backup(self):
        return next(path for path in self.args.backup_root.iterdir() if path.is_dir())

    def test_success_keeps_recovery_point_and_changes_only_adguard(self):
        UPGRADE.upgrade(self.args)
        backup = self.backup()
        self.assertTrue((backup / 'COMPLETE').exists())
        self.assertTrue((backup / 'volumes.tar').exists())
        self.assertEqual(self.compose.read_text(), self.original.replace(OLD, TARGET))
        self.assertEqual(self.image, TARGET)
        self.assertFalse((backup / 'preflight').exists())

    def test_failures_before_cutover_keep_original_service_and_data(self):
        for mode in ('config-fail', 'backup-fail', 'baseline-dns-fail', 'concurrent-edit'):
            with self.subTest(mode=mode):
                self.mode = mode
                with self.assertRaises(RuntimeError):
                    UPGRADE.upgrade(self.args)
                self.assertEqual(self.image, OLD)
                self.assertTrue(self.running)
                self.assertEqual((self.paths['conf'] / 'data').read_text(), 'original-conf')
                self.assertFalse(any(call[:2] == ('docker', 'compose') and 'up' in call
                                     for call in self.calls))
                self.compose.write_text(self.original)

    def test_health_and_recreation_failures_restore_both_volumes(self):
        for mode in ('api-fail', 'settings-fail', 'dns-fail', 'cutover-fail'):
            with self.subTest(mode=mode):
                self.mode = mode
                with self.assertRaises(RuntimeError):
                    UPGRADE.upgrade(self.args)
                self.assertEqual(self.compose.read_text(), self.original)
                self.assertEqual(self.image, OLD)
                self.assertTrue(self.running)
                for short in ('conf', 'work'):
                    self.assertEqual((self.paths[short] / 'data').read_text(), 'original-' + short)
                self.assertTrue(any(self.args.backup_root.glob('*/ROLLED_BACK')))

    def test_manual_rollback_preserves_original_snapshot(self):
        UPGRADE.upgrade(self.args)
        UPGRADE.rollback(self.args, self.backup())
        self.assertEqual(self.image, OLD)
        self.assertEqual(self.compose.read_text(), self.original)
        self.assertTrue((self.backup() / 'volumes.tar').exists())

    def test_failed_restore_keeps_recovery_artifacts_and_does_not_start_wrong_image(self):
        self.mode = 'restore-fail'
        with self.assertRaisesRegex(RuntimeError, 'restore failed'):
            UPGRADE.upgrade(self.args)
        self.assertFalse(self.running)
        self.assertTrue((self.backup() / 'volumes.tar').exists())
        self.assertFalse((self.backup() / 'ROLLED_BACK').exists())

    def test_missing_config_never_stops_dns(self):
        (self.paths['conf'] / 'AdGuardHome.yaml').unlink()
        with self.assertRaisesRegex(RuntimeError, 'Missing explicit'):
            UPGRADE.upgrade(self.args)
        self.assertFalse(any(call[1] == 'stop' for call in self.calls))

    def test_manual_rollback_rejects_corrupt_backup_before_stopping(self):
        UPGRADE.upgrade(self.args)
        (self.backup() / 'volumes.tar').write_bytes(b'corrupt')
        self.calls.clear()
        with self.assertRaisesRegex(RuntimeError, 'checksum'):
            UPGRADE.rollback(self.args, self.backup())
        self.assertFalse(any(call[1] == 'stop' for call in self.calls))

    def test_manual_rollback_rejects_unrelated_compose_edits(self):
        UPGRADE.upgrade(self.args)
        self.compose.write_text(self.compose.read_text() + '# later edit\n')
        self.calls.clear()
        with self.assertRaisesRegex(RuntimeError, 'unrelated edits'):
            UPGRADE.rollback(self.args, self.backup())
        self.assertFalse(any(call[1] == 'stop' for call in self.calls))

    def test_manual_rollback_rejects_changed_environment(self):
        UPGRADE.upgrade(self.args)
        (self.app / '.env').write_text('ADGUARD_DNS_PORT=5353\n')
        self.calls.clear()
        with self.assertRaisesRegex(RuntimeError, 'environment changed'):
            UPGRADE.rollback(self.args, self.backup())
        self.assertFalse(any(call[1] == 'stop' for call in self.calls))

    def test_plan_and_already_current_are_read_only(self):
        self.args.mode = 'plan'
        UPGRADE.upgrade(self.args)
        self.args.mode = 'upgrade'
        self.args.target_image = OLD
        UPGRADE.upgrade(self.args)
        self.assertFalse(self.args.backup_root.exists())
        self.assertFalse(any(call[1] in ('pull', 'stop', 'run') for call in self.calls))

    def test_insufficient_space_fails_before_copy_or_shutdown(self):
        with patch.object(UPGRADE.shutil, 'disk_usage', return_value=argparse.Namespace(free=0)):
            with self.assertRaisesRegex(RuntimeError, 'Insufficient free space'):
                UPGRADE.upgrade(self.args)
        self.assertFalse(any(call[1] in ('stop', 'cp') for call in self.calls))

    def test_unpinned_or_unreviewed_target_is_rejected(self):
        for image in ('adguard/adguardhome:latest', TARGET.replace('v1.0.0', 'v2.0.0')):
            self.args.target_image = image
            with self.assertRaisesRegex(RuntimeError, 'digest-pinned'):
                UPGRADE.upgrade(self.args)
        self.assertFalse(self.args.backup_root.exists())

    @unittest.skipUnless(shutil.which('ansible-playbook'), 'Ansible is not installed')
    def test_playbook_requires_confirmation_before_resolving_secrets(self):
        inventory = self.root / 'inventory.ini'
        inventory.write_text('[townhaus_caddy]\nlocalhost ansible_connection=local\n')
        env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(self.root / 'ansible-local'))
        result = subprocess.run(
            ['ansible-playbook', '-i', str(inventory),
             str(ROOT / 'ansible/playbooks/upgrade_adguard.yml')],
            cwd=ROOT, env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Run --check for a read-only upgrade plan', result.stdout + result.stderr)
        self.assertNotIn('Resolve AdGuard API credentials', result.stdout)


if __name__ == '__main__':
    unittest.main()
