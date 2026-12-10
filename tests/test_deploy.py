import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location('platform_deploy', Path(__file__).parents[1] / 'scripts/deploy.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def release(digest='a'):
    return {'schemaVersion': 1, 'backendCommit': 'b' * 40,
            'images': {key: f'registry.example/platform-{key}@sha256:{digest * 64}' for key in module.SERVICES}}


class ReleaseTest(unittest.TestCase):
    def test_partial_release_keeps_unselected_images_and_their_original_commits(self):
        old = release('c')
        incoming = {'schemaVersion': 2, 'backendCommit': 'd' * 40,
                    'images': {'resource': release('e')['images']['resource']},
                    'serviceCommits': {'resource': 'd' * 40}}
        merged = module.merge_release(incoming, old)
        self.assertEqual(merged['images']['identity'], old['images']['identity'])
        self.assertEqual(merged['images']['resource'], incoming['images']['resource'])
        self.assertEqual(merged['serviceCommits'], {'identity': 'b' * 40, 'resource': 'd' * 40, 'support': 'b' * 40})

    def test_first_deployment_requires_all_services(self):
        incoming = {'schemaVersion': 2, 'backendCommit': 'b' * 40,
                    'images': {'resource': release()['images']['resource']}, 'serviceCommits': {'resource': 'b' * 40}}
        with self.assertRaisesRegex(ValueError, 'first deployment'):
            module.merge_release(incoming, None)

    def test_partial_deployment_only_updates_selected_container_and_records_complete_state(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            old = release('c')
            (directory/'current.json').write_text(json.dumps(old), encoding='utf-8')
            incoming = {'schemaVersion': 2, 'backendCommit': 'd' * 40,
                        'images': {'support': release('e')['images']['support']}, 'serviceCommits': {'support': 'd' * 40}}
            (directory/'incoming.json').write_text(json.dumps(incoming), encoding='utf-8')
            platform = object.__new__(module.Platform)
            platform.runtime = directory
            platform.environment = 'dev'
            platform.compose = Mock()
            platform.health = Mock()
            platform.deploy(directory/'incoming.json')
            calls = platform.compose.call_args_list
            self.assertEqual(calls[1].args, ('app', 'pull', 'platform-support-service'))
            self.assertEqual(calls[2].args, ('app', 'up', '-d', '--no-deps', 'platform-support-service'))
            current = json.loads((directory/'current.json').read_text(encoding='utf-8'))
            self.assertEqual(set(current['images']), set(module.SERVICES))
            self.assertEqual(current['images']['resource'], old['images']['resource'])
            self.assertEqual(current['updatedServices'], ['support'])
            self.assertEqual(json.loads((directory/'previous.json').read_text(encoding='utf-8')), old)

    def test_prod_accepts_full_test_snapshot_with_mixed_service_versions(self):
        tested = {**module.merge_release(release(), None), 'environment': 'test', 'deployedAt': '2026-12-10T00:00:00Z'}
        tested['serviceCommits']['support'] = 'c' * 40
        module.validate_tested_release(tested, tested)
        altered = {**tested, 'serviceCommits': {**tested['serviceCommits'], 'support': 'd' * 40}}
        with self.assertRaisesRegex(ValueError, 'currently deployed TEST'):
            module.validate_tested_release(altered, tested)

    def test_partial_release_cannot_be_promoted_to_prod(self):
        incoming = {'schemaVersion': 2, 'backendCommit': 'b' * 40,
                    'images': {'support': release()['images']['support']}, 'serviceCommits': {'support': 'b' * 40}}
        with self.assertRaisesRegex(ValueError, 'complete release'):
            module.validate_tested_release(incoming, {**release(), 'environment': 'test', 'deployedAt': 'now'})

    def test_failed_partial_deployment_restores_only_selected_service(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            old = release('c')
            (directory/'current.json').write_text(json.dumps(old), encoding='utf-8')
            incoming = {'schemaVersion': 2, 'backendCommit': 'd' * 40,
                        'images': {'resource': release('e')['images']['resource']},
                        'serviceCommits': {'resource': 'd' * 40}}
            (directory/'incoming.json').write_text(json.dumps(incoming), encoding='utf-8')
            platform = object.__new__(module.Platform)
            platform.runtime = directory
            platform.environment = 'dev'
            platform.compose = Mock()
            platform.health = Mock(side_effect=[RuntimeError('failed health'), None])
            with self.assertRaisesRegex(RuntimeError, 'failed health'):
                platform.deploy(directory/'incoming.json')
            self.assertEqual(platform.compose.call_args.args,
                             ('app', 'up', '-d', '--no-deps', 'platform-resource-service'))
            self.assertEqual(platform.compose.call_args.kwargs['extra']['RESOURCE_IMAGE'], old['images']['resource'])
            self.assertEqual(json.loads((directory/'current.json').read_text(encoding='utf-8')), old)

    def test_local_and_container_nacos_yaml_have_literal_addresses(self):
        values = {'NACOS_SERVER_ADDR': '127.0.0.1:8848', 'SSH_HOST': '113.44.243.40',
                  'MYSQL_ROOT_PASSWORD': 'test-db-secret', 'IDENTITY_BOOTSTRAP_PASSWORD': 'test-admin-secret',
                  'IDENTITY_BOOTSTRAP_TOKEN': 'test-bootstrap', 'IDENTITY_INTERNAL_TOKEN': 'test-identity-token',
                  'RESOURCE_BOOTSTRAP_TOKEN': 'test-resource-token', 'SUPPORT_INTERNAL_TOKEN': 'test-support-token'}
        for profile, db in [('dev', '113.44.243.40:13306'), ('prod', 'mysql:3306')]:
            for service in module.SERVICES:
                template = module.ROOT/'nacos/configs'/f'platform-{service}-service-{profile}.yaml'
                content = module.render_nacos(template, values)
                self.assertNotIn('${', content)
                self.assertIn(f'jdbc:mysql://{db}/platform_{service}', content)
                self.assertIn('"test-db-secret"', content)
                self.assertNotIn('service-url', content)

    def test_nacos_seed_preserves_existing_console_configuration(self):
        platform = object.__new__(module.Platform)
        platform.env_file = Path('/nonexistent/.env')
        platform.values = {'NACOS_SERVER_ADDR': '127.0.0.1:8848', 'NACOS_USERNAME': 'nacos', 'NACOS_PASSWORD': 'test'}
        with unittest.mock.patch.object(module, 'request', side_effect=lambda url, fields=None, **kw:
                '{"accessToken":"test-token"}' if url.endswith('/login') else 'existing-console-config') as request:
            platform.publish_nacos()
        self.assertEqual(request.call_count, 7)
        self.assertTrue(all(call.args[0].endswith('/login') or '/configs?' in call.args[0]
                            for call in request.call_args_list))

    def test_nacos_readback_waits_for_first_publish_cache(self):
        import urllib.error
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            (directory/'nacos/configs').mkdir(parents=True)
            (directory/'nacos/configs/platform-identity-service-prod.yaml').write_text('server: {}')
            platform = object.__new__(module.Platform)
            platform.env_file = directory/'.env'
            platform.values = {'NACOS_SERVER_ADDR': '127.0.0.1:8848', 'NACOS_USERNAME': 'nacos', 'NACOS_PASSWORD': 'test'}
            missing = urllib.error.HTTPError('http://nacos/configs', 404, 'cache not ready', {}, None)
            with unittest.mock.patch.object(module, 'ROOT', directory), \
                 unittest.mock.patch.object(module, 'render_nacos', return_value='server: {}'), \
                 unittest.mock.patch.object(module.time, 'sleep') as sleep, \
                 unittest.mock.patch.object(module, 'request', side_effect=[
                     '{"accessToken":"test-token"}', missing, 'true', missing, 'server: {}']):
                platform.publish_nacos()
                sleep.assert_called_once_with(0.5)

    def test_rejects_mutable_image_tag(self):
        data = release()
        data['images']['identity'] = 'example/identity:latest'
        with self.assertRaisesRegex(ValueError, 'immutable'):
            module.validate_release(data)

    def test_health_failure_restores_previous_app_images_without_changing_record(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            old = release('c')
            (directory/'current.json').write_text(json.dumps(old))
            incoming = directory/'incoming.json'
            incoming.write_text(json.dumps(release()))
            platform = object.__new__(module.Platform)
            platform.runtime = directory
            platform.environment = 'dev'
            platform.compose = Mock()
            platform.health = Mock(side_effect=[RuntimeError('failed health'), None])

            with self.assertRaisesRegex(RuntimeError, 'failed health'):
                platform.deploy(incoming)

            self.assertEqual(json.loads((directory/'current.json').read_text()), old)
            self.assertEqual(platform.health.call_args.args[0], old)
            self.assertEqual(platform.compose.call_args.kwargs['extra']['IDENTITY_IMAGE'], old['images']['identity'])

    def test_pull_failure_does_not_replace_running_applications(self):
        with tempfile.TemporaryDirectory() as temp:
            incoming = Path(temp)/'incoming.json'
            incoming.write_text(json.dumps(release()))
            platform = object.__new__(module.Platform)
            platform.runtime = Path(temp)
            platform.environment = 'dev'
            platform.compose = Mock(side_effect=[None, RuntimeError('pull failed')])
            platform.health = Mock()

            with self.assertRaisesRegex(RuntimeError, 'pull failed'):
                platform.deploy(incoming)
            self.assertEqual(platform.compose.call_count, 2)
            platform.health.assert_not_called()

    def test_prod_requires_current_test_record_before_pulling_images(self):
        with tempfile.TemporaryDirectory() as temp:
            incoming = Path(temp)/'incoming.json'
            incoming.write_text(json.dumps(release()))
            platform = object.__new__(module.Platform)
            platform.runtime = Path(temp)
            platform.environment = 'prod'
            platform.compose = Mock()
            with self.assertRaises(FileNotFoundError):
                platform.deploy(incoming)
            platform.compose.assert_not_called()

    def test_prod_rejects_a_different_commit_or_digest_from_test(self):
        incoming = release()
        tested = {**release(), 'environment': 'test', 'deployedAt': '2026-12-10T00:00:00+00:00'}
        module.validate_tested_release(incoming, tested)
        for change in ({'backendCommit': 'c' * 40}, {'images': release('d')['images']}, {'environment': 'dev'}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'currently deployed TEST'):
                module.validate_tested_release(incoming, {**tested, **change})


if __name__ == '__main__':
    unittest.main()
