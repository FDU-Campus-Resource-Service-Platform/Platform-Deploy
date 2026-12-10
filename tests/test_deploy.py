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
