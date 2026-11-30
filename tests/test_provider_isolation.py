"""실제 프로세스를 시작하지 않는 provider 격리 회귀."""
import importlib.util
import pathlib
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ProviderIsolationTests(unittest.TestCase):
    def test_unmatched_configured_provider_cannot_escape_fake_codex(self):
        spec = importlib.util.spec_from_file_location(
            'isolation', ROOT / 'tests/provider_isolation.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        configured = tomllib.loads((ROOT / 'orchestration/runner/adapters/claude.toml').read_text())['base']
        command = ['/unowned/provider/' + pathlib.Path(configured[0]).name, *configured[1:]]
        with tempfile.TemporaryDirectory() as folder:
            fake = pathlib.Path(folder) / 'codex'
            fake.write_text('#!/bin/sh\nexit 0\n')
            fake.chmod(0o700)
            # 예전 fixture는 codex만 만들었다. resolve 결과를 조작해도 launch는 spy뿐이다.
            with patch.object(subprocess, 'Popen') as launch:
                with module.ProviderIsolation({fake}) as guard:
                    with self.assertRaises(RuntimeError):
                        subprocess.Popen([*command, 'never send'])
                launch.assert_not_called()
                self.assertEqual(len(guard.blocked), 1)


    def test_fake_capture_and_tamper_fail_closed(self):
        import json
        spec = importlib.util.spec_from_file_location('isolation_smoke', ROOT / 'tests/provider_isolation.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            fake = pathlib.Path(folder) / 'claude'
            fake.write_text('#!/bin/sh\nprintf fake-provider\n')
            fake.chmod(0o700)
            with module.ProviderIsolation({fake}) as guard:
                result = subprocess.run([str(fake), '$(literal)', '`literal`'],
                                        capture_output=True, text=True, shell=False)
                self.assertEqual(result.stdout, 'fake-provider')
                self.assertEqual(len(guard.captured), 1)
                self.assertEqual(guard.captured[0]['resolved'], str(fake.resolve()))
                fake.write_text('#!/bin/sh\nexit 1\n')
                with self.assertRaises(RuntimeError):
                    subprocess.run([str(fake)])
                with self.assertRaises(RuntimeError):
                    subprocess.run('claude -p never', shell=True)
                self.assertEqual(len(guard.blocked), 2)
            print('ISOLATION_CAPTURE ' + json.dumps(guard.captured))


if __name__ == '__main__':
    unittest.main()
