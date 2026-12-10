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
    def test_local_and_container_nacos_yaml_have_literal_addresses(self):
        values = {'NACOS_SERVER_ADDR': '127.0.0.1:8848', 'SSH_HOST': '113.44.243.40',
                  'MYSQL_ROOT_PASSWORD': 'test-db-secret', 'IDENTITY_BOOTSTRAP_PASSWORD': 'test-admin-secret',
                  'IDENTITY_BOOTSTRAP_TOKEN': 'test-bootstrap', 'IDENTITY_INTERNAL_TOKEN': 'test-identity-token',
                  'RESOURCE_BOOTSTRAP_TOKEN': 'test-resource-token', 'SUPPORT_INTERNAL_TOKEN': 'test-support-token'}
        for profile, db, gateway in [('dev', '113.44.243.40:13306', 'http://113.44.243.40'),
                                     ('prod', 'mysql:3306', 'http://apisix:9080')]:
            for service in module.SERVICES:
                template = module.ROOT/'nacos/configs'/f'platform-{service}-service-{profile}.yaml'
                content = module.render_nacos(template, values)
                self.assertNotIn('${', content)
                self.assertIn(f'jdbc:mysql://{db}/platform_{service}', content)
                self.assertIn('"test-db-secret"', content)
                if service != 'identity':
                    self.assertIn(f'"{gateway}"', content)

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

    def test_prod_requires_tracked_test_approval_before_pulling_images(self):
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


if __name__ == '__main__':
    unittest.main()
