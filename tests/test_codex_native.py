import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / 'adapters/codex/native.py'

class NativeTests(unittest.TestCase):
    def invoke(self, tool, value):
        with tempfile.TemporaryDirectory() as cwd:
            (Path(cwd)/'.claude').mkdir()
            (Path(cwd)/'.claude/private-project').touch()
            return subprocess.run(['python3', str(ADAPTER)], input=json.dumps({
                'hook_event_name':'PreToolUse', 'cwd':cwd, 'tool_name':tool,
                'tool_input':value}), text=True, capture_output=True)

    def test_patch_bad(self):
        r = self.invoke('apply_patch', {'command':'*** Begin Patch\n*** Add File: Bad.kt\n+val x = value!!\n*** End Patch'})
        self.assertEqual(json.loads(r.stdout)['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_patch_good(self):
        result = self.invoke('apply_patch', {'command':'*** Begin Patch\n*** Add File: Good.kt\n+val x = requireNotNull(value)\n*** End Patch'})
        self.assertEqual(result.returncode, 0)
        self.assertNotEqual(json.loads(result.stdout or '{}').get('hookSpecificOutput', {}).get('permissionDecision'), 'deny')

    def test_malformed_denied(self):
        self.assertEqual(json.loads(self.invoke('apply_patch', {}).stdout)['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_shell_literal_denied(self):
        self.assertEqual(json.loads(self.invoke('Bash', {'command':"printf 'val x = value!!' > Bad.kt"}).stdout)['hookSpecificOutput']['permissionDecision'], 'deny')

class BuildTests(unittest.TestCase):
    def test_home_and_preservation(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('codex_build', ROOT/'adapters/codex/build.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp)/'source', Path(tmp)/'target'
            source.mkdir(); target.mkdir()
            (source/'one').mkdir(); ((source/'two').resolve()).mkdir()
            (target/'one').symlink_to('/unowned')
            module.link_items(str(source), str(target))
            self.assertEqual((target/'one').readlink(), Path('/unowned'))
            self.assertEqual((target/'two').resolve(), (source/'two').resolve())

class InstallTests(unittest.TestCase):
    def test_disposable_home_preserves_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home/'hooks.json').write_text(json.dumps({'description':'unowned', 'hooks':{'PreToolUse':[{'hooks':[{'type':'command','command':'echo foreign'}]}]}}))
            (home/'config.toml').write_text('# unowned config')
            (home/'rules').mkdir()
            (home/'rules/default.rules').write_text('# unowned rules')
            import os
            environment = dict(os.environ, CODEX_HOME=tmp)
            for _ in range(2):
                r = subprocess.run(['python3',str(ROOT/'adapters/codex/build.py'),'--install'],env=environment,capture_output=True,text=True)
                self.assertEqual(r.returncode,0,r.stderr)
            hooks = json.loads((home/'hooks.json').read_text())
            self.assertEqual(hooks['description'],'unowned')
            commands = [h['command'] for entry in hooks['hooks']['PreToolUse'] for h in entry['hooks']]
            self.assertIn('echo foreign',commands)
            self.assertEqual(sum('/native.py' in c for c in commands),1)
            all_commands = [h['command'] for entries in hooks['hooks'].values() for entry in entries for h in entry['hooks']]
            self.assertEqual(sum('/private-friction-log.sh' in c for c in all_commands), 1)
            self.assertEqual((home/'config.toml').read_text(),'# unowned config')
            self.assertEqual((home/'rules/default.rules').read_text(),'# unowned rules')

class ForeignRegistryTests(unittest.TestCase):
    def test_only_declared_external_hook_is_not_orphan(self):
        import importlib.machinery
        import importlib.util
        import shutil
        loader = importlib.machinery.SourceFileLoader('registry_cli', str(ROOT/'bin/harness'))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp)
            shutil.copytree(ROOT/'hooks', fixture/'hooks')
            shutil.copy2(ROOT/'policy.json', fixture/'policy.json')
            (fixture/'hooks/herdr-agent-state.sh').write_text('# external fixture')
            (fixture/'hooks/unknown-owner.sh').write_text('# unknown fixture')
            module.HARNESS = tmp
            warnings = []
            module.warn = warnings.append
            module.lint_gates()
            self.assertFalse(any('herdr-agent-state.sh' in w for w in warnings), warnings)
            self.assertTrue(any('unknown-owner.sh' in w for w in warnings), warnings)

if __name__ == '__main__':
    unittest.main()
