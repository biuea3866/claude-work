"""테스트 프로세스 전용 실행 경계. 전역 설정과 부모 PATH는 바꾸지 않는다."""
import atexit
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class ProviderIsolation:
    def __init__(self, owned=()):
        self.owned = {}
        self.blocked = []
        self.captured = []
        self.launched = []
        self.reviewed_shell = set()
        self.original = subprocess.Popen
        self.standard = {Path(sys.executable).resolve()}
        git = shutil.which('git')
        if git:
            self.standard.add(Path(git).resolve())
        self.checker = Path(__file__).resolve().parents[1] / 'hooks/lib/private-forbidden-patterns.py'
        for path in owned:
            self.register(path)

    def register(self, path):
        proposed = Path(path)
        resolved = proposed.resolve(strict=True)
        if proposed.is_symlink() or not resolved.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            raise RuntimeError('소유 임시 fake 경로가 아님')
        if resolved.stat().st_uid != os.getuid() or not resolved.read_bytes().startswith(b'#!/bin/sh\n'):
            raise RuntimeError('검토된 테스트 shell fake가 아님')
        if not resolved.is_file() or not os.access(resolved, os.X_OK):
            raise RuntimeError('fake 실행 파일이 아님')
        self.owned[resolved] = digest(resolved)

    def trusted_tool(self, resolved, argv, env):
        root = Path(__file__).resolve().parents[1]
        temporary = Path(env.get('HARNESS_RUNS_DIR', '/')).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        script = Path(argv[1]).resolve() if isinstance(argv, (list, tuple)) and len(argv) > 1 else None
        if resolved == Path(sys.executable).resolve():
            return (script in (self.checker.resolve(), root / 'skills/private-design/scripts/design_check.py')
                    or (script == root / 'bin/harness' and len(argv) > 2
                        and argv[2] in ('role', 'lint', 'plan') and '--install' not in argv)
                    or (script == root / 'bin/harness-feedback' and temporary))
        if resolved and resolved.name == 'bash':
            return temporary and script in {root / 'hooks/private-friction-bind.sh', root / 'hooks/private-friction-log.sh'}
        return resolved in self.standard

    def launch(self, argv, *args, **kwargs):
        env = kwargs.get('env') or os.environ
        audited = bool(isinstance(argv, str) and argv in self.reviewed_shell and kwargs.get('shell'))
        if audited:
            argv, kwargs['shell'] = ['/bin/sh', '-c', argv], False
            kwargs['env'] = dict(env, PATH=str(Path(sys.executable).parent) + ':/usr/bin:/bin')
        resolved = None
        if isinstance(argv, (list, tuple)) and argv and not kwargs.get('shell') and not kwargs.get('executable'):
            command = os.fsdecode(argv[0])
            found = command if os.path.isabs(command) else shutil.which(command, path=env.get('PATH', ''))
            if not found:
                self.blocked.append({'argv': list(argv), 'resolved': None})
                raise FileNotFoundError(command)
            if found:
                candidate = Path(found)
                if not candidate.is_absolute():
                    candidate = Path(kwargs.get('cwd') or os.getcwd()) / candidate
                resolved = candidate.resolve()
        owned = resolved in self.owned and digest(resolved) == self.owned[resolved]
        standard = self.trusted_tool(resolved, argv, env) or (audited and resolved == Path('/bin/sh').resolve())
        if not owned and not standard:
            self.blocked.append({'argv': list(argv) if isinstance(argv, (list, tuple)) else str(argv),
                                 'resolved': str(resolved)})
            raise RuntimeError('소유 fake 또는 승인된 테스트 도구 외 실행 차단')
        if owned:
            self.captured.append({'argv': list(argv), 'resolved': str(resolved),
                                  'sha256': self.owned[resolved]})
        argv = [str(resolved), *argv[1:]]
        if owned:
            kwargs['env'] = dict(env, PATH='/usr/bin:/bin')
        elif resolved.name == 'bash':
            kwargs['env'] = dict(env, PATH=str(Path(sys.executable).parent) + ':/usr/bin:/bin')
        elif resolved.name == 'git':
            kwargs['env'] = dict(env, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
            argv[1:1] = ['-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false']
        process = self.original(argv, *args, **kwargs)
        self.launched.append({'argv': list(argv), 'resolved': str(resolved),
                              'ownedFake': owned, 'trustedTestTool': standard})
        return process

    def __enter__(self):
        self.patcher = patch.object(subprocess, 'Popen', self.launch)
        self.patcher.start()
        return self

    def __exit__(self, *args):
        self.patcher.stop()
        return False


_ACTIVE = None


def install():
    global _ACTIVE
    if _ACTIVE is not None:
        return _ACTIVE
    folder = tempfile.TemporaryDirectory(prefix='harness-owned-providers-')
    root = Path(folder.name)
    fake = '''#!/bin/sh
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = "-o" ]; then out="$2"; fi
  shift
done
if [ -n "$out" ]; then
  echo '{"doc_path":"x.md","ok":true}' > "$out"
else
  cat > /dev/null
  echo '{"result":"{\\"doc_path\\":\\"x.md\\",\\"ok\\":true}"}'
fi
'''
    paths = []
    for name in ('codex', 'claude', 'gemini', 'cursor', 'opencode'):
        path = root / name
        path.write_text(fake)
        path.chmod(0o700)
        paths.append(path)
    prior_path = os.environ.get('PATH', '')
    os.environ['PATH'] = str(root) + os.pathsep + prior_path
    guard = ProviderIsolation(paths)
    guard.__enter__()

    def finish():
        evidence = {'ownedFakeCalls': guard.captured, 'blocked': guard.blocked,
                    'allowedLaunches': guard.launched,
                    'liveProviderCalls': sum(not c['ownedFake'] and not c['trustedTestTool']
                                             for c in guard.launched),
                    'boundary': 'Popen resolved path + SHA allowlist'}
        print('PROVIDER_ISOLATION ' + json.dumps(evidence))
        guard.__exit__()
        os.environ['PATH'] = prior_path
        folder.cleanup()

    original_chmod = os.chmod

    def register_written_fake(path, mode, *args, **kwargs):
        original_chmod(path, mode, *args, **kwargs)
        candidate = Path(path)
        if candidate.is_file() and mode & 0o111 and candidate.read_bytes().startswith(b'#!/bin/sh\n'):
            guard.register(candidate)

    os.chmod = register_written_fake
    atexit.register(finish)
    _ACTIVE = guard
    return guard


if __name__ == '__main__':
    import runpy
    target = Path(sys.argv[1]).resolve()
    if target.parent != Path(__file__).resolve().parent or not target.name.startswith('test_'):
        raise SystemExit('정확한 테스트 파일만 허용한다')
    sys.modules['provider_isolation'] = sys.modules[__name__]
    sys.argv = [str(target), *sys.argv[2:]]
    install()
    runpy.run_path(str(target), run_name='__main__')
