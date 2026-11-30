"""하네스 로드 계약: 실제 runner 경계의 payload와 호출 수를 검사한다."""
import hashlib
import contextlib
import io
import runpy
import shlex
import sys
import copy
import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from provider_isolation import install
PROVIDER_GUARD = install()

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('load_contract_dispatch', ROOT / 'orchestration/runner/dispatch.py')
DISPATCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(DISPATCH)


class RunnerLoadBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = pathlib.Path(self.temporary.name)
        self.adapter = {'id': 'capture', 'base': ['never-launch-provider'],
                        'prompt_delivery': 'argv', 'result': 'stdout_envelope',
                        'envelope_result_key': 'result', 'flags': {}}
        self.spec = {'id': 'contract', 'role': 'implement.be', 'runtime': 'capture',
                     'prompt': '한국어\r\n😀 $(touch forbidden) `echo literal`',
                     'agent_file': None, 'upstream': [], 'contract_file': None,
                     'cwd': str(self.directory), 'timeout_sec': 2,
                     'ticket': {'id': 'HARNESS-LOAD-01', 'files_touched': ['Example.kt']}}

    def execute(self, spec=None, approved=False, bundle_change=None, harness_root=ROOT, target_kinds=None, actual=False, overrides=None, context_files=None):
        calls = []
        real_run = subprocess.run

        def capture(argv, **kwargs):
            calls.append((argv, kwargs))
            if actual:
                return real_run(argv, **kwargs)
            return subprocess.CompletedProcess(argv, 0, '{"result":"{}"}', '')

        with patch.object(DISPATCH.subprocess, 'run', side_effect=capture):
            try:
                chosen = spec or self.spec
                prompt = DISPATCH.build_prompt(chosen, {})
                kwargs = {}
                if approved:
                    body_path = self.directory / 'body.txt'
                    context_path = self.directory / 'context.json'
                    body_path.write_bytes(chosen['prompt'].encode())
                    context_path.write_text(json.dumps({'role': chosen['role'], 'repoRoot': str(ROOT),
                        'files_touched': chosen['ticket']['files_touched'] if context_files is None else context_files,
                        'targetKinds': target_kinds if target_kinds is not None else {'Example.kt': 'BE'},
                        'overrides': overrides or [], 'userDirectives': []}))
                    pins = {'entry_identity': {'run': 'fixture', 'node': chosen['id'], 'attempt': 1},
                            'approval': 'HARNESS-LOAD-01',
                            'body': {'path': str(body_path), 'sha256': hashlib.sha256(body_path.read_bytes()).hexdigest()},
                            'context': {'path': str(context_path), 'sha256': hashlib.sha256(context_path.read_bytes()).hexdigest()}}
                    kwargs = {'approved_inputs': pins, 'body_path': body_path,
                              'context_path': context_path, 'harness_root': harness_root}
                    bundle = DISPATCH.build_prompt_bundle(chosen, {}, pins, harness_root)
                    if bundle_change:
                        bundle = bundle_change(bundle)
                    prompt = bundle.payload.decode('utf-8')
                    if approved == 'legacy':
                        receipt_path = self.directory / 'receipt.json'
                        receipt_path.write_text(json.dumps(bundle.receipt))
                        kwargs['receipt_path'] = receipt_path
                    else:
                        kwargs['prompt_bundle'] = bundle
                result = DISPATCH.execute_attempt(chosen, self.adapter,
                                                  str(self.directory / 'output'), prompt, 1, **kwargs)
            except DISPATCH.DispatchError as error:
                return b'', {'status': 'failed', 'exit_code': 2, 'error': str(error)}, calls
        return prompt.encode('utf-8'), result, calls

    def test_str_execution_without_independent_approval_blocks_adapter(self):
        _, result, calls = self.execute()
        self.assertEqual(len(calls), 0, '승인 원본 없는 str 실행이 adapter에 도달함')
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['exit_code'], 2)

    def test_approved_bundle_full_be_rules_reach_actual_adapter(self):
        payload, result, calls = self.execute(approved=True)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][-1].encode('utf-8'), payload)
        for relative in ('rules/00-core-directives.md',
                         'rules/private-be-code-convention.md',
                         'rules/private-test-strength.md', 'rules/private-pipeline-ops.md'):
            with self.subTest(source=relative):
                self.assertTrue((ROOT / relative).read_bytes() in payload, relative)
        self.assertEqual(result['status'], 'ok')

    def test_owned_fake_receives_exact_argv_and_stdin_utf8_bytes(self):
        for delivery in ('argv', 'stdin'):
            with self.subTest(delivery=delivery):
                capture = self.directory / (delivery + '.bin')
                count = self.directory / (delivery + '.count')
                fake = self.directory / ('fake-' + delivery)
                transport = ('/bin/cat > ' + shlex.quote(str(capture)) if delivery == 'stdin'
                             else 'for last in "$@"; do :; done\nprintf %s "$last" > ' + shlex.quote(str(capture)))
                fake.write_text('#!/bin/sh\nprintf call >> ' + shlex.quote(str(count))
                                + '\n' + transport + '\necho ' + shlex.quote(json.dumps({'result': '{}'})) + '\n')
                fake.chmod(0o700)
                PROVIDER_GUARD.register(fake)
                self.adapter = dict(self.adapter, base=[str(fake)], prompt_delivery=delivery)
                payload, result, calls = self.execute(approved=True, actual=True)
                self.assertEqual(len(calls), 1)
                self.assertEqual(count.read_bytes(), b'call')
                self.assertEqual(capture.read_bytes(), payload)
                self.assertEqual(result['status'], 'ok')
                print('TRANSPORT_CAPTURE ' + json.dumps({'delivery': delivery, 'calls': len(calls),
                    'received_utf8': capture.read_bytes().decode('utf-8'),
                    'received_sha256': hashlib.sha256(capture.read_bytes()).hexdigest(),
                    'payload_sha256': hashlib.sha256(payload).hexdigest()}))
                self.assertFalse((self.directory / 'forbidden').exists())
                self.assertTrue((ROOT / 'rules/private-be-code-convention.md').read_bytes() in payload)

    def test_approved_role_and_mixed_target_sources_at_actual_adapter(self):
        review_extra = ['private-code-review-criteria', 'private-fe-convention',
                        'private-be-architecture-rule', 'private-log-safety',
                        'private-guard-design', 'private-reimplementation-parity']
        kinds = {'Example.kt': 'BE', 'schema.sql': 'DB', 'view.ts': 'FE', 'Dockerfile': 'INFRA'}
        for role in ('implement.be', 'implement.mysql', 'implement.fe', 'review.code', 'review.infra'):
            for target in ({'Example.kt': 'BE'}, kinds):
                spec = dict(self.spec, role=role,
                            ticket={'id': 'HARNESS-LOAD-01', 'files_touched': list(target)})
                with self.subTest(role=role, target=target):
                    payload, result, calls = self.execute(spec, approved=True, target_kinds=target)
                    self.assertEqual(len(calls), 1)
                    self.assertEqual(calls[0][0][-1].encode('utf-8'), payload)
                    ids = ['00-core-directives', 'private-be-code-convention',
                           'private-test-strength', 'private-pipeline-ops']
                    if role in ('implement.mysql', 'review.infra') or 'DB' in target.values():
                        ids.append('private-db-schema-convention')
                    if role.startswith('review.'):
                        ids += review_extra
                    if 'FE' in target.values() or role == 'implement.fe':
                        ids.append('private-fe-convention')
                    for identity in ids:
                        self.assertTrue((ROOT / ('rules/' + identity + '.md')).read_bytes()
                                        in payload, identity)
                    self.assertEqual(result['status'], 'ok')

    def test_explicit_approved_legacy_full_rules_at_adapter(self):
        payload, result, calls = self.execute(approved='legacy')
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0][-1].encode(), payload)
        self.assertTrue((ROOT / 'rules/private-be-code-convention.md').read_bytes() in payload)
        self.assertEqual(result['status'], 'ok')

    def test_bundle_payload_tamper_blocks_actual_adapter(self):
        def tamper(bundle):
            return DISPATCH.PromptBundle(payload=b'forged payload', receipt=bundle.receipt,
                                         body=bundle.body, context_bytes=bundle.context_bytes,
                                         approved_inputs=bundle.approved_inputs)
        _, result, calls = self.execute(approved=True, bundle_change=tamper)
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['exit_code'], 2)

    def test_bundle_body_context_offset_and_manifest_tamper_block_adapter(self):
        for kind in ('body', 'raw-context', 'offset', 'manifest'):
            def tamper(bundle):
                receipt = copy.deepcopy(bundle.receipt)
                body, context = bundle.body, bundle.context_bytes
                if kind == 'body':
                    body = b'forged body'
                elif kind == 'raw-context':
                    original = (self.directory / 'context.json').read_bytes()
                    context = original + b' '
                    self.assertEqual(json.loads(original), json.loads(context))
                elif kind == 'offset':
                    receipt['body'] = {'start': -1, 'end': 1}
                else:
                    receipt['sources'] = []
                return DISPATCH.PromptBundle(payload=bundle.payload, receipt=receipt,
                    body=body, context_bytes=context, approved_inputs=bundle.approved_inputs)
            with self.subTest(kind=kind):
                _, result, calls = self.execute(approved=True, bundle_change=tamper)
                self.assertEqual(len(calls), 0)
                self.assertEqual(result['exit_code'], 2)

    def test_source_change_between_bundle_and_execute_blocks_adapter(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            for identity in ('00-core-directives', 'private-be-code-convention',
                             'private-test-strength', 'private-pipeline-ops'):
                relative = 'rules/' + identity + '.md'
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((ROOT / relative).read_bytes())
            def change_source(bundle):
                source = root / 'rules/private-pipeline-ops.md'
                source.write_bytes(source.read_bytes() + b'\nchanged')
                return bundle
            _, result, calls = self.execute(approved=True, bundle_change=change_source,
                                             harness_root=root)
            self.assertEqual(len(calls), 0)
            self.assertEqual(result['exit_code'], 2)

    def test_unapproved_override_conflict_blocks_adapter(self):
        override = {'id': 'private-be-code-convention', 'path': 'missing-override.md'}
        _, result, calls = self.execute(approved=True, overrides=[override])
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['exit_code'], 2)

    def test_context_ticket_file_set_mismatch_blocks_adapter(self):
        _, result, calls = self.execute(approved=True, context_files=['Other.kt'],
                                         target_kinds={'Other.kt': 'BE'})
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['exit_code'], 2)

    def test_unknown_role_blocks_adapter(self):
        _, result, calls = self.execute(dict(self.spec, role='unsupported.role'), approved=True)
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['exit_code'], 2)

    def test_empty_ticket_files_blocks_adapter(self):
        ticket = {'id': 'HARNESS-LOAD-01', 'files_touched': []}
        _, result, calls = self.execute(dict(self.spec, ticket=ticket), approved=True)
        self.assertEqual(len(calls), 0)
        self.assertEqual(result['exit_code'], 2)


class ReceiptProtocolTests(unittest.TestCase):
    def setUp(self):
        module_spec = importlib.util.spec_from_file_location(
            'contract_receipt', ROOT / 'orchestration/runner/load_receipt.py')
        self.receipt = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(self.receipt)
        self.body = '한국어\r\n😀 $(literal) `literal`'.encode()
        self.context = json.dumps({'role': 'implement.be', 'repoRoot': str(ROOT),
                                   'files_touched': ['Example.kt'],
                                   'targetKinds': {'Example.kt': 'BE'},
                                   'overrides': [], 'userDirectives': []}).encode()
        self.source_paths = ['rules/00-core-directives.md',
                             'rules/private-be-code-convention.md',
                             'rules/private-test-strength.md', 'rules/private-pipeline-ops.md']

    def fixture(self):
        payload = '# 작업 본문\n'.encode('utf-8') + self.body
        manifest = []
        for relative in self.source_paths:
            raw = (ROOT / relative).read_bytes()
            identity = pathlib.Path(relative).stem.removeprefix('00-')
            payload += ('\n# 필수 원문 global:' + identity + '\n').encode()
            start = len(payload)
            payload += raw
            manifest.append({'id': identity, 'origin': 'global', 'path': relative,
                             'sha256': hashlib.sha256(raw).hexdigest(),
                             'start': start, 'end': len(payload), 'headings': {
                                 'private-be-code-convention': ['## 금지 패턴 (위반 시 즉시 중단 — private-code-reviewer p1)',
                                     '## 네이밍 컨벤션', '### 도메인 기반 네이밍 (과도한 추상화 금지)',
                                     '## 사용자 명시 규칙 — 작성 시작부터 필수'],
                                 'private-test-strength': ['## 규칙', '## 구현 보고에 첨부']
                             }.get(identity, [])})
        receipt = {'version': 1, 'body': {'start': len('# 작업 본문\n'.encode('utf-8')),
                   'end': len('# 작업 본문\n'.encode('utf-8')) + len(self.body)},
                   'body_sha256': hashlib.sha256(self.body).hexdigest(),
                   'context_sha256': hashlib.sha256(self.context).hexdigest(),
                   'payload_sha256': hashlib.sha256(payload).hexdigest(),
                   'sources': manifest}
        return payload, receipt

    def test_assemble_preserves_all_source_bytes(self):
        payload, receipt = self.receipt.assemble(self.body, self.context, ROOT)
        self.assertTrue(payload.startswith('# 작업 본문\n'.encode('utf-8') + self.body))
        for relative in self.source_paths:
            self.assertTrue((ROOT / relative).read_bytes() in payload, relative)
        self.assertEqual(receipt['context_sha256'], hashlib.sha256(self.context).hexdigest())

    def test_independent_body_defeats_joint_payload_receipt_rehash(self):
        payload, receipt = self.fixture()
        forged = payload.replace(self.body, b'X' * len(self.body), 1)
        receipt['body_sha256'] = hashlib.sha256(b'X' * len(self.body)).hexdigest()
        receipt['payload_sha256'] = hashlib.sha256(forged).hexdigest()
        with self.assertRaises(self.receipt.LoadContractError):
            self.receipt.verify(forged, receipt, self.body, self.context, ROOT)

    def test_raw_context_whitespace_same_parsed_json_rejected(self):
        payload, receipt = self.fixture()
        changed = self.context + b' \n'
        self.assertEqual(json.loads(changed), json.loads(self.context))
        with self.assertRaises(self.receipt.LoadContractError):
            self.receipt.verify(payload, receipt, self.body, changed, ROOT)

    def test_missing_mandatory_manifest_rejected(self):
        payload, receipt = self.fixture()
        receipt['sources'].pop()
        with self.assertRaises(self.receipt.LoadContractError):
            self.receipt.verify(payload, receipt, self.body, self.context, ROOT)

    def test_tampered_offsets_rejected(self):
        payload, receipt = self.fixture()
        receipt['sources'][0]['start'] += 1
        with self.assertRaises(self.receipt.LoadContractError):
            self.receipt.verify(payload, receipt, self.body, self.context, ROOT)

    def test_payload_removing_each_test_rule_rejected(self):
        payload, receipt = self.fixture()
        for number in range(1, 14):
            prefix = (str(number) + '. **').encode()
            lines = (ROOT / 'rules/private-test-strength.md').read_bytes().splitlines(keepends=True)
            matching = [line for line in lines if line.startswith(prefix)]
            self.assertTrue(matching, str(number))
            changed = payload.replace(matching[-1], b'', 1)
            forged = copy.deepcopy(receipt)
            forged['payload_sha256'] = hashlib.sha256(changed).hexdigest()
            with self.subTest(rule=number):
                with self.assertRaises(self.receipt.LoadContractError):
                    self.receipt.verify(changed, forged, self.body, self.context, ROOT)

    def test_be_full_names_abbreviation_requirement_cannot_be_removed(self):
        payload, receipt = self.fixture()
        naming = [line for line in (ROOT / 'rules/private-be-code-convention.md').read_bytes().splitlines(True)
                  if line.startswith('- 변수명 풀네임 강제'.encode())]
        self.assertEqual(len(naming), 1)
        changed = payload.replace(naming[0], b'', 1)
        receipt['payload_sha256'] = hashlib.sha256(changed).hexdigest()
        with self.assertRaises(self.receipt.LoadContractError):
            self.receipt.verify(changed, receipt, self.body, self.context, ROOT)

    def test_source_bytes_changed_after_assembly_rejected(self):
        payload, receipt = self.fixture()
        with tempfile.TemporaryDirectory() as temporary:
            root = pathlib.Path(temporary)
            for relative in self.source_paths:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / relative).read_bytes())
            changed = root / self.source_paths[-1]
            changed.write_bytes(changed.read_bytes() + b'\nchanged')
            with self.assertRaises(self.receipt.LoadContractError):
                self.receipt.verify(payload, receipt, self.body, self.context, root)

    def test_heading_shift_preserved_and_missing_duplicate_heading_rejected(self):
        relative = 'rules/private-be-code-convention.md'
        heading = '## 네이밍 컨벤션'
        for mode in ('shift', 'missing', 'duplicate'):
            with tempfile.TemporaryDirectory() as temporary:
                root = pathlib.Path(temporary)
                for path in self.source_paths:
                    target = root / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes((ROOT / path).read_bytes())
                source = (root / relative).read_text()
                if mode == 'shift':
                    source = '\n' * 10 + source
                elif mode == 'missing':
                    source = source.replace(heading, '## 대체 제목')
                else:
                    source += '\n' + heading + '\n'
                (root / relative).write_text(source)
                with self.subTest(mode=mode):
                    if mode == 'shift':
                        payload, _ = self.receipt.assemble(self.body, self.context, root)
                        self.assertTrue(source.encode() in payload)
                    else:
                        with self.assertRaises(self.receipt.LoadContractError):
                            self.receipt.assemble(self.body, self.context, root)

    def test_missing_source_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(self.receipt.LoadContractError):
                self.receipt.assemble(self.body, self.context, pathlib.Path(temporary))

    def test_body_boundaries_overlap_and_hidden_tail_rejected(self):
        payload, receipt = self.fixture()
        for kind in ('body', 'overlap', 'tail'):
            forged = copy.deepcopy(receipt)
            changed = payload
            if kind == 'body':
                forged['body']['start'] += 1
            elif kind == 'overlap':
                forged['sources'][1]['start'] = forged['sources'][0]['start']
            else:
                changed += b'hidden tail'
                forged['payload_sha256'] = hashlib.sha256(changed).hexdigest()
            with self.subTest(kind=kind):
                with self.assertRaises(self.receipt.LoadContractError):
                    self.receipt.verify(changed, forged, self.body, self.context, ROOT)

    def test_invalid_utf8_and_nul_body_rejected(self):
        for body in (b'\xff', b'body\0'):
            with self.subTest(body=body):
                with self.assertRaises(self.receipt.LoadContractError):
                    self.receipt.assemble(body, self.context, ROOT)

    def test_invalid_utf8_nul_and_context_json_rejected(self):
        for context in (b'\xff', b'{}\0', b'{'):
            with self.subTest(context=context):
                with self.assertRaises(self.receipt.LoadContractError):
                    self.receipt.assemble(self.body, context, ROOT)

    def test_invalid_role_files_and_override_rejected(self):
        original = json.loads(self.context)
        for change in ({'role': 'unknown'}, {'files_touched': []},
                       {'files_touched': ['Example.kt', 'Example.kt']},
                       {'files_touched': ['../escape.kt']},
                       {'targetKinds': {'Example.kt': 'UNKNOWN'}},
                       {'overrides': [{'id': 'private-be-code-convention',
                                       'path': 'missing-override.md'}]}):
            with self.subTest(change=change):
                context = json.dumps(dict(original, **change)).encode()
                with self.assertRaises(self.receipt.LoadContractError):
                    self.receipt.assemble(self.body, context, ROOT)

    def test_approved_local_override_keeps_global_mandatory_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = pathlib.Path(temporary)
            override = repository / '.harness/rules/private-be-code-convention.md'
            override.parent.mkdir(parents=True)
            override.write_bytes(('---\nid: private-be-code-convention\n---\n'
                                  '사용자 승인 로컬 추가 지침\n').encode())
            approved = {'id': 'private-be-code-convention', 'path': str(override),
                        'sha256': hashlib.sha256(override.read_bytes()).hexdigest(),
                        'approval': 'HARNESS-LOAD-01'}
            context = dict(json.loads(self.context), repoRoot=str(repository),
                           overrides=[approved], userDirectives=['로컬 추가 지침 승인'])
            payload, receipt = self.receipt.assemble(self.body, json.dumps(context).encode(), ROOT)
            for raw in ((ROOT / 'rules/private-be-code-convention.md').read_bytes(), override.read_bytes()):
                self.assertTrue(raw in payload)
            self.assertIn('HARNESS-LOAD-01', json.dumps(receipt))

    def test_review_records_absent_repo_instructions(self):
        with tempfile.TemporaryDirectory() as temporary:
            context = dict(json.loads(self.context), role='review.code', repoRoot=temporary)
            _, receipt = self.receipt.assemble(self.body, json.dumps(context).encode(), ROOT)
            absent = receipt.get('contextualAbsences', [])
            self.assertIn(str(pathlib.Path(temporary) / 'CLAUDE.md'),
                          [item['path'] for item in absent if item['state'] == 'absent'])

    def test_review_includes_repo_and_approved_design_context_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = pathlib.Path(temporary)
            instructions = repository / 'CLAUDE.md'
            design = repository / 'approved-design.md'
            instructions.write_bytes('저장소 고유 지침\r\n'.encode())
            design.write_bytes('승인된 기능 설계 😀\n'.encode())
            context = dict(json.loads(self.context), role='review.code', repoRoot=str(repository),
                           contextualSources=[{'path': str(design),
                               'sha256': hashlib.sha256(design.read_bytes()).hexdigest()}])
            payload, _ = self.receipt.assemble(self.body, json.dumps(context).encode(), ROOT)
            self.assertTrue(instructions.read_bytes() in payload)
            self.assertTrue(design.read_bytes() in payload)

    def test_role_target_unions_include_full_sources(self):
        for role in ('implement.be', 'implement.mysql', 'implement.fe', 'review.code', 'review.infra'):
            for kinds in ({'A.kt': 'BE'}, {'schema.sql': 'DB'}, {'view.ts': 'FE'}, {'Dockerfile': 'INFRA'},
                          {'A.kt': 'BE', 'view.ts': 'FE', 'schema.sql': 'DB', 'Dockerfile': 'INFRA'}):
                with self.subTest(role=role, kinds=kinds):
                    context = dict(json.loads(self.context), role=role,
                                   files_touched=list(kinds), targetKinds=kinds)
                    sources = self.receipt.select_sources(context, ROOT)
                    ids = {source.id for source in sources}
                    required = {'core-directives', 'private-test-strength', 'private-pipeline-ops'}
                    if role != 'implement.fe' or {'BE', 'DB'} & set(kinds.values()):
                        required.add('private-be-code-convention')
                    if role in ('implement.mysql', 'review.infra') or 'DB' in kinds.values():
                        required.add('private-db-schema-convention')
                    if role.startswith('review.'):
                        required.update({'private-code-review-criteria', 'private-fe-convention',
                                         'private-be-architecture-rule', 'private-log-safety',
                                         'private-guard-design', 'private-reimplementation-parity'})
                    if 'FE' in kinds.values() or role == 'implement.fe':
                        required.add('private-fe-convention')
                    self.assertEqual(ids, required)


class ApprovedInputBoundaryTests(unittest.TestCase):
    fixture = ReceiptProtocolTests.fixture

    def setUp(self):
        ReceiptProtocolTests.setUp(self)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = pathlib.Path(self.temp.name)
        self.body_path = self.folder / 'body.txt'
        self.context_path = self.folder / 'context.json'
        self.body_path.write_bytes(self.body)
        self.context_path.write_bytes(self.context)
        self.identity = {'run': 'harness-load-01', 'node': 'implement', 'attempt': 1}
        self.approved = {'entry_identity': self.identity, 'approval': 'HARNESS-LOAD-01',
                         'body': {'path': str(self.body_path.resolve()),
                                  'sha256': hashlib.sha256(self.body).hexdigest()},
                         'context': {'path': str(self.context_path.resolve()),
                                     'sha256': hashlib.sha256(self.context).hexdigest()}}

    def manual_boundary(self, body=None, context=None, body_path=None, approved=None, joint_forgery=False):
        payload, receipt = self.fixture()
        if context is not None:
            receipt['context_sha256'] = hashlib.sha256(context).hexdigest()
        if body is not None:
            delta = len(body) - len(self.body)
            payload = payload.replace(self.body, body, 1)
            receipt['body_sha256'] = hashlib.sha256(body).hexdigest()
            receipt['body']['end'] += delta
            for source in receipt['sources']:
                source['start'] += delta
                source['end'] += delta
            receipt['payload_sha256'] = hashlib.sha256(payload).hexdigest()
        if joint_forgery:
            replacement = b'X' * len(self.body)
            payload = payload.replace(self.body, replacement, 1)
            receipt['body_sha256'] = hashlib.sha256(replacement).hexdigest()
            receipt['payload_sha256'] = hashlib.sha256(payload).hexdigest()
        if body is not None:
            self.body_path.write_bytes(body)
        if context is not None:
            self.context_path.write_bytes(context)
        payload_path = self.folder / 'task-spec.txt'
        receipt_path = self.folder / 'receipt.json'
        payload_path.write_bytes(payload)
        receipt_path.write_text(json.dumps(receipt))
        payload = payload_path.read_bytes()
        receipt = json.loads(receipt_path.read_bytes())
        calls = []
        body = (body_path or self.body_path).read_bytes()
        context = self.context_path.read_bytes()
        code = 0
        try:
            self.receipt.check_approved_inputs(
                body, context, approved or self.approved, self.identity,
                body_path=body_path or self.body_path, context_path=self.context_path)
            self.receipt.verify(payload, receipt, body, context, ROOT)
        except self.receipt.LoadContractError:
            code = 2
        else:
            with patch.object(subprocess, 'run') as process:
                subprocess.run(['orca', 'orchestration', 'worker-start', '--spec',
                                payload.decode('utf-8')], shell=False, check=True)
                calls = process.call_args_list
        print('MANUAL_BOUNDARY ' + json.dumps({'exit': code, 'calls': len(calls),
            'approved': approved or self.approved, 'body_utf8': body.decode('utf-8'),
            'context_utf8': context.decode('utf-8'), 'receipt': receipt,
            'payload_sha256': hashlib.sha256(payload).hexdigest()}))
        return code, calls, payload

    def cli(self, args):
        script = ROOT / 'orchestration/runner/load_receipt.py'
        output = io.StringIO()
        code = 0
        with patch.object(sys, 'argv', [str(script), *args]), contextlib.redirect_stdout(output):
            try:
                runpy.run_path(str(script), run_name='__main__')
            except SystemExit as error:
                code = error.code
        return code, output.getvalue()

    def cli_args(self):
        pins = self.folder / 'approved-inputs.json'
        pins.write_text(json.dumps(self.approved))
        return ['prepare', '--body', str(self.body_path), '--context', str(self.context_path),
                '--payload', str(self.folder / 'task-spec.txt'), '--receipt',
                str(self.folder / 'receipt.json'), '--harness-root', str(ROOT),
                '--approved-inputs', str(pins)]

    def test_cli_prepare_verify_preserves_raw_payload(self):
        args = self.cli_args()
        code, output = self.cli(args)
        self.assertEqual(code, 0)
        self.assertTrue((self.folder / 'task-spec.txt').is_file())
        self.assertTrue(output.strip())
        self.assertEqual(json.loads(output)['ok'], True)
        self.assertIn('code', json.loads(output))
        payload = (self.folder / 'task-spec.txt').read_bytes()
        self.assertTrue(self.body in payload)
        self.assertTrue((ROOT / 'rules/private-test-strength.md').read_bytes() in payload)
        self.assertEqual(self.cli(['verify'] + args[1:])[0], 0)
        self.assertEqual((self.folder / 'task-spec.txt').read_bytes(), payload)

    def test_cli_missing_file_is_read_error_three(self):
        args = self.cli_args()
        self.body_path.unlink()
        self.assertEqual(self.cli(args)[0], 3)

    def test_cli_missing_mandatory_argument_is_two(self):
        self.assertEqual(self.cli(['verify', '--harness-root', str(ROOT)])[0], 2)

    def test_manual_valid_same_memory_bytes_and_shell_false(self):
        code, calls, payload = self.manual_boundary()
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0][-1].encode(), payload)
        self.assertFalse(calls[0].kwargs['shell'])
        self.assertTrue(b'$(literal)' in payload and b'`literal`' in payload)

    def test_manual_approved_raw_context_whitespace_blocks_call(self):
        code, calls, _ = self.manual_boundary(context=self.context + b' ')
        self.assertEqual(len(calls), 0)
        self.assertEqual(code, 2)

    def test_manual_joint_body_payload_receipt_rehash_blocks_call(self):
        code, calls, _ = self.manual_boundary(joint_forgery=True)
        self.assertEqual(len(calls), 0)
        self.assertEqual(code, 2)

    def test_manual_independent_body_change_blocks_call(self):
        code, calls, _ = self.manual_boundary(body=b'forged body')
        self.assertEqual(len(calls), 0)
        self.assertEqual(code, 2)

    def test_manual_same_content_wrong_provenance_blocks_call(self):
        other = self.folder / 'other.txt'
        other.write_bytes(self.body)
        code, calls, _ = self.manual_boundary(body_path=other)
        self.assertEqual(len(calls), 0)
        self.assertEqual(code, 2)

    def test_manual_changed_pin_or_entry_identity_blocks_call(self):
        for field in ('body', 'context', 'entry_identity'):
            changed = copy.deepcopy(self.approved)
            if field == 'entry_identity':
                changed[field]['attempt'] = 2
            else:
                changed[field]['sha256'] = '0' * 64
            with self.subTest(field=field):
                code, calls, _ = self.manual_boundary(approved=changed)
                self.assertEqual(len(calls), 0)
                self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()
