"""승인 원문과 필수 규칙을 보존하는 바이트 단위 로드 계약."""
from pathlib import Path, PurePosixPath
from typing import NamedTuple
import argparse
import hashlib
import json
import re
import sys

BASE = {'implement.be': 'CBTP', 'implement.mysql': 'CBDTP', 'implement.fe': 'CFTP',
        'review.code': 'CBFTPR', 'review.infra': 'CBDTPR'}
IDS = {'C': 'core-directives', 'B': 'private-be-code-convention',
       'D': 'private-db-schema-convention', 'F': 'private-fe-convention',
       'T': 'private-test-strength', 'P': 'private-pipeline-ops',
       'R': 'private-code-review-criteria'}
REVIEW = ['private-be-architecture-rule', 'private-log-safety',
          'private-guard-design', 'private-reimplementation-parity']
HEADINGS = {'private-be-code-convention': [
    '## 금지 패턴 (위반 시 즉시 중단 — private-code-reviewer p1)', '## 네이밍 컨벤션',
    '### 도메인 기반 네이밍 (과도한 추상화 금지)', '## 사용자 명시 규칙 — 작성 시작부터 필수'],
    'private-test-strength': ['## 규칙', '## 구현 보고에 첨부']}
PREFIX = '# 작업 본문\n'.encode()


class LoadContractError(ValueError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def require(condition, code='INPUT_INVALID'):
    if not condition:
        raise LoadContractError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def text(raw):
    try:
        value = raw.decode('utf-8', errors='strict')
    except (UnicodeError, AttributeError):
        raise LoadContractError('INPUT_INVALID') from None
    require('\0' not in value)
    return value


def reject_constant(value):
    raise LoadContractError('INPUT_INVALID')


def parsed(raw):
    try:
        value = json.loads(text(raw), parse_constant=reject_constant)
    except (ValueError, TypeError):
        raise LoadContractError('INPUT_INVALID') from None
    require(isinstance(value, dict))
    return value


def digest_valid(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None


def context_valid(context):
    require(isinstance(context, dict) and isinstance(context.get('role'), str) and context['role'] in BASE)
    paths, kinds = context.get('files_touched'), context.get('targetKinds')
    require(isinstance(paths, list) and bool(paths) and isinstance(kinds, dict))
    require(all(isinstance(path, str) and path and '\0' not in path for path in paths))
    require(all(not PurePosixPath(path).is_absolute() and '..' not in PurePosixPath(path).parts
                and '\\' not in path for path in paths))
    require(len({str(PurePosixPath(path)) for path in paths}) == len(paths))
    require(set(kinds) == set(paths) and all(kind in ('BE', 'DB', 'FE', 'INFRA') for kind in kinds.values()))
    require(isinstance(context.get('repoRoot'), str) and bool(context['repoRoot']))
    require(isinstance(context.get('overrides'), list) and isinstance(context.get('userDirectives'), list))


class Source(NamedTuple):
    id: str
    path: Path
    origin: str
    raw: bytes
    headings: list


def headings_from(raw):
    headings, fence = [], None
    for line in text(raw).splitlines():
        stripped = line.lstrip(' ')
        marker = re.match(r'(`{3,}|~{3,})', stripped)
        if marker:
            if fence is None:
                fence = marker.group(1)
            elif stripped.startswith(fence):
                fence = None
        elif fence is None and len(line) - len(stripped) <= 3 and re.match(r'#{1,6} ', stripped):
            headings.append(stripped)
    return headings


def source(identity, path, origin):
    try:
        raw = path.read_bytes()
    except OSError:
        raise LoadContractError('SOURCE_MISSING') from None
    require(bool(raw), 'SOURCE_INVALID')
    value = text(raw)
    required = list(HEADINGS.get(identity, [])) if origin == 'global' else []
    if origin != 'context':
        require(value.lstrip('\r\n').startswith('---'), 'SOURCE_INVALID')
        require(len(re.findall(r'^id:\s*' + re.escape(identity) + r'\s*$', value, re.M)) == 1, 'SOURCE_INVALID')
    actual = headings_from(raw)
    require(all(actual.count(heading) == 1 for heading in required), 'SOURCE_INVALID')
    return Source(identity, path.resolve(), origin, raw, required)


def select_sources(context: dict, harness_root: Path) -> list[Source]:
    context_valid(context)
    symbols = set(BASE[context['role']])
    if 'DB' in context['targetKinds'].values():
        symbols.update('BD')
    if 'BE' in context['targetKinds'].values():
        symbols.add('B')
    if 'FE' in context['targetKinds'].values():
        symbols.add('F')
    if context['role'].startswith('review.'):
        symbols.add('F')
    identities = [IDS[key] for key in 'CBDFTPR' if key in symbols]
    if context['role'].startswith('review.'):
        identities += REVIEW
    selected = [source(identity, harness_root / 'rules' /
                       ('00-core-directives.md' if identity == 'core-directives' else identity + '.md'),
                       'global') for identity in identities]
    repository = Path(context['repoRoot']).resolve()
    seen = set()
    for override in context['overrides']:
        require(isinstance(override, dict), 'OVERRIDE_CONFLICT')
        require(override.get('approval') and digest_valid(override.get('sha256')), 'OVERRIDE_CONFLICT')
        path = Path(override.get('path', '')).resolve()
        require(path.is_relative_to(repository / '.harness') and path.is_file(), 'OVERRIDE_CONFLICT')
        identity = override.get('id')
        require(identity in identities and identity not in seen, 'OVERRIDE_CONFLICT')
        seen.add(identity)
        item = source(identity, path, 'repo')
        require(sha(item.raw) == override['sha256'], 'OVERRIDE_CONFLICT')
        selected.append(item)
    require(len({(item.origin, item.id) for item in selected}) == len(selected), 'SOURCE_INVALID')
    return selected


def contextual_sources(context):
    selected = []
    repository = Path(context['repoRoot']).resolve()
    if context['role'].startswith('review.'):
        instructions = repository / 'CLAUDE.md'
        if instructions.exists():
            selected.append(source('CLAUDE.md', instructions, 'context'))
        for document in context.get('contextualSources', []):
            require(isinstance(document, dict) and digest_valid(document.get('sha256')))
            item = source(Path(document['path']).name, Path(document['path']), 'context')
            require(sha(item.raw) == document['sha256'], 'SOURCE_CHANGED')
            selected.append(item)
    return selected


def assemble(body: bytes, context_bytes: bytes, harness_root: Path) -> tuple[bytes, dict]:
    text(body)
    context = parsed(context_bytes)
    selected = select_sources(context, Path(harness_root)) + contextual_sources(context)
    payload = PREFIX + body
    receipt = {'version': 1, 'body_sha256': sha(body), 'context_sha256': sha(context_bytes),
               'body': {'start': len(PREFIX), 'end': len(payload)}, 'sources': [],
               'overrides': context['overrides'], 'contextualAbsences': []}
    for item in selected:
        payload += ('\n# 필수 원문 ' + item.origin + ':' + item.id + '\n').encode()
        start = len(payload)
        payload += item.raw
        path = str(item.path.relative_to(Path(harness_root).resolve())) if item.origin == 'global' else str(item.path)
        receipt['sources'].append({'id': item.id, 'origin': item.origin, 'path': path,
                                   'sha256': sha(item.raw), 'start': start, 'end': len(payload),
                                   'headings': item.headings})
    if context['role'].startswith('review.'):
        path = Path(context['repoRoot']) / 'CLAUDE.md'
        if not path.exists():
            receipt['contextualAbsences'].append({'path': str(path), 'state': 'absent'})
    receipt['payload_sha256'] = sha(payload)
    return payload, receipt


def verify(payload: bytes, receipt: dict, body: bytes, context_bytes: bytes, harness_root: Path) -> None:
    require(isinstance(receipt, dict) and type(receipt.get('version')) is int and receipt['version'] == 1)
    for field, raw, code in [('body_sha256', body, 'BODY_TAMPER'),
                             ('context_sha256', context_bytes, 'CONTEXT_TAMPER'),
                             ('payload_sha256', payload, 'PAYLOAD_TAMPER')]:
        require(digest_valid(receipt.get(field)) and receipt[field] == sha(raw), code)
    text(payload)
    expected_payload, expected = assemble(body, context_bytes, harness_root)
    entries = receipt.get('sources')
    require(isinstance(entries, list) and all(isinstance(item, dict) for item in entries))
    require(all(all(isinstance(item.get(key), str) for key in ('origin', 'id', 'path'))
                and digest_valid(item.get('sha256')) for item in entries), 'SOURCE_INVALID')
    actual_ids = [(item.get('origin'), item.get('id')) for item in entries]
    require(len(set(actual_ids)) == len(actual_ids), 'SOURCE_INVALID')
    required_ids = {(item['origin'], item['id']) for item in expected['sources']}
    require(required_ids <= set(actual_ids), 'MANDATORY_MISSING')
    ranges = [receipt.get('body')] + entries
    last = 0
    for index, item in enumerate(ranges):
        require(isinstance(item, dict), 'OFFSET_INVALID')
        start, end = item.get('start'), item.get('end')
        require(type(start) is int and type(end) is int and last <= start <= end <= len(payload)
                and (index == 0 or start < end), 'OFFSET_INVALID')
        last = end
    require(receipt['body'] == expected['body'], 'BODY_TAMPER')
    for item, canonical in zip(entries, expected['sources']):
        require(item.get('sha256') == canonical['sha256'], 'SOURCE_CHANGED')
    require(entries == expected['sources'], 'SOURCE_INVALID')
    require(receipt.get('overrides', []) == expected['overrides'], 'OVERRIDE_CONFLICT')
    require(receipt.get('contextualAbsences', []) == expected['contextualAbsences'], 'SOURCE_CHANGED')
    require(payload == expected_payload, 'BODY_TAMPER')


def approved_path(value):
    """승인 시 캡처한 경로는 파일/사용자 디렉터리 symlink를 다시 따라가서 바꾸지 않는다."""
    require(isinstance(value, str) and Path(value).is_absolute())
    path = Path(value)
    # /var 같은 플랫폼 최상위 별칭만 정규화하고 승인된 나머지 경로는 고정한다.
    head = Path(*path.parts[:2]) if len(path.parts) > 2 else Path(path.anchor)
    return head.resolve() / path.relative_to(head)


def check_approved_inputs(body: bytes, context_bytes: bytes, approved_inputs: dict,
                          entry_identity: dict, *, body_path: Path, context_path: Path) -> None:
    require(isinstance(approved_inputs, dict) and bool(approved_inputs.get('approval')))
    identity = approved_inputs.get('entry_identity')
    require(isinstance(identity, dict) and identity == entry_identity)
    require(isinstance(identity.get('run'), str) and bool(identity['run'])
            and isinstance(identity.get('node'), str) and bool(identity['node'])
            and type(identity.get('attempt')) is int and identity['attempt'] >= 1)
    for name, raw, path in [('body', body, body_path), ('context', context_bytes, context_path)]:
        pin = approved_inputs.get(name)
        require(isinstance(pin, dict) and digest_valid(pin.get('sha256')))
        require(approved_path(pin.get('path')) == Path(path).resolve(), 'PROVENANCE_MISMATCH')
        require(sha(raw) == pin['sha256'], 'APPROVAL_MISMATCH')
        text(raw)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['prepare', 'verify'])
    for name in ('body', 'context', 'payload', 'receipt', 'harness-root', 'approved-inputs'):
        parser.add_argument('--' + name, required=True)
    try:
        args = parser.parse_args(argv)
        body_path, context_path = Path(args.body), Path(args.context)
        body, context_bytes = body_path.read_bytes(), context_path.read_bytes()
        approved = parsed(Path(args.approved_inputs).read_bytes())
        check_approved_inputs(body, context_bytes, approved, approved.get('entry_identity'),
                              body_path=body_path, context_path=context_path)
        if args.command == 'prepare':
            payload, receipt = assemble(body, context_bytes, Path(args.harness_root))
            Path(args.payload).write_bytes(payload)
            Path(args.receipt).write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        else:
            payload = Path(args.payload).read_bytes()
            receipt = parsed(Path(args.receipt).read_bytes())
            verify(payload, receipt, body, context_bytes, Path(args.harness_root))
        print(json.dumps({'ok': True, 'code': 'OK'}))
        return 0
    except SystemExit as error:
        if error.code:
            print(json.dumps({'ok': False, 'code': 'INPUT_INVALID'}))
        return error.code
    except (LoadContractError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'ok': False, 'code': getattr(error, 'code', 'INPUT_INVALID')}))
        return 2
    except OSError:
        print(json.dumps({'ok': False, 'code': 'READ_ERROR'}))
        return 3
    except Exception:
        print(json.dumps({'ok': False, 'code': 'INTERNAL_ERROR'}))
        return 3


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
