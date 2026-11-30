#!/usr/bin/env python3
"""Native Codex PreToolUse bridge; explicit denial even on malformed input.

Payload contract: https://learn.chatgpt.com/docs/hooks#pretooluse
Shell inspection is lexical only; not an arbitrary-program write sandbox.
"""
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def deny(reason):
    print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
        'permissionDecision': 'deny', 'permissionDecisionReason': reason}}))


def check(script, payload, cwd):
    result = subprocess.run(['bash', str(ROOT/'hooks'/script)],
        input=json.dumps(payload), text=True, capture_output=True, cwd=cwd, timeout=25)
    if result.returncode:
        raise ValueError(result.stderr or f'{script}: exit {result.returncode}')


def main():
    try:
        data = json.load(sys.stdin)
        if data.get('hook_event_name') != 'PreToolUse':
            raise ValueError('Expected PreToolUse')
        name, args = data['tool_name'], data['tool_input']
        cwd = data.get('tool_cwd') or data['cwd']
        if not isinstance(args, dict):
            raise ValueError('Expected tool_input object')
        print('[harness-native] PreToolUse inspected', file=sys.stderr)
        if name in ('Bash', 'exec_command', 'shell', 'shell_command'):
            command = args.get('command', args.get('cmd'))
            if not isinstance(command, str):
                raise ValueError('Missing shell command')
            normalized = dict(data, tool_name='Bash', tool_input={'command': command})
            for script in ('private-block-env-read.sh', 'private-block-destructive.sh'):
                check(script, normalized, cwd)
            # Literal shell writes: conservative lexical defense. Encoded/generated
            # writes and interactive stdin require an OS sandbox, not a regex.
            private = any((p/'.claude/private-project').exists() for p in (Path(cwd), *Path(cwd).parents))
            if private and re.search(r'!!(?![=!])', command) and re.search(r'\.(kt|kts)\b', command):
                raise ValueError('no-double-bang: literal Kotlin shell payload')
        elif name == 'apply_patch':
            patch = args.get('command')
            if not isinstance(patch, str) or not patch.startswith('*** Begin Patch\n') or not patch.rstrip().endswith('*** End Patch'):
                raise ValueError('Malformed apply_patch command')
            sections = re.split(r'^\*\*\* (?:Add|Update|Delete) File: ', patch, flags=re.M)[1:]
            if not sections:
                raise ValueError('No patch file sections')
            for section in sections:
                path, _, body = section.partition('\n')
                content = '\n'.join(line[1:] for line in body.splitlines() if line.startswith('+'))
                payload = dict(data, tool_name='Write', tool_input={
                    'file_path': str(Path(cwd)/path), 'content': content})
                for script in ('private-secrets-edit-guard.sh', 'private-forbidden-patterns.sh'):
                    check(script, payload, cwd)
        print('{}')
    except Exception as exc:
        deny(str(exc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
