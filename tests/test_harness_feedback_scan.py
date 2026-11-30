"""리뷰 레이아웃별 실제 지적 집계 회귀 시험."""
import json
import contextlib
import io
import runpy
import tempfile
import unittest
from pathlib import Path

from provider_isolation import install
PROVIDER_GUARD = install()

FEEDBACK = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'bin/harness-feedback'))


class FeedbackScanTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.run = Path(self.temporary.name)

    def review(self, directory, findings=None):
        path = self.run / directory / 'result.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'verdict': 'APPROVED' if findings == [] else 'REQUEST_CHANGES', 'findings': findings if findings is not None else [{'level': 'p2', 'problem': '변수명 축약', 'file': 'Example.kt'}]}))
        return path

    def scan(self, minimum=2):
        return FEEDBACK['scan'](self.run, minimum)

    def test_nested_two_tickets(self):
        for ticket in ('DB-19', 'BE-34'):
            self.review(f'reviews/{ticket}/attempt-1')
        rows, total = self.scan()
        self.assertEqual(total, 2)
        self.assertEqual(rows[0]['tickets'], ['BE-34', 'DB-19'])
        self.assertEqual(rows[0]['class'], 'abbreviation')
        self.assertTrue(rows[0]['repeated'])
        self.assertEqual(rows[0]['status'], 'LOAD_MISS')
        self.assertFalse(self.scan(3)[0][0]['repeated'])

    def test_legacy_flat_and_mixed_rounds(self):
        self.review('review-DB-19')
        self.review('reviews/DB-19/attempt-2')
        self.review('review-custom')
        rows, total = self.scan()
        self.assertEqual(total, 3)
        self.assertEqual(rows[0]['multi_round_tickets'], ['DB-19'])
        self.assertEqual(rows[0]['tickets'], ['DB-19', 'custom'])

    def test_legacy_rounds_and_flat_semantics(self):
        for directory in ('review-DB-19', 'review-DB-19-r2', 'review_custom'):
            self.review(directory)
        rows, total = self.scan()
        self.assertEqual(total, 3)
        self.assertEqual(rows[0]['multi_round_tickets'], ['DB-19'])
        self.assertIn('review_custom', rows[0]['tickets'])

    def test_approved_malformed_unrelated_and_levels(self):
        self.review('reviews/OK/attempt-1', [])
        self.review('review-broken').write_text('{invalid')
        self.review('reviews/BROKEN/attempt-1').write_text('[]')
        for directory in ('implement/DB-19/attempt-1', 'artifacts/reviews/DB-19/attempt-1', 'reviews/DB-19/artifact', 'reviews/DB-19/attempt-x'):
            self.review(directory)
        self.assertEqual(self.scan(), ([], 0))
        self.review('review-levels', [{'level': level, 'problem': '축약'} for level in ('p0', 'p1', 'p2', 'p3')])
        self.assertEqual(self.scan()[1], 3)

    def test_alias_is_once_but_copies_are_reviews(self):
        original = self.review('reviews/DB-19/attempt-1')
        (self.run / 'review-DB-19').symlink_to(original.parent, target_is_directory=True)
        self.assertEqual(self.scan()[1], 1)
        self.review('reviews/BE-34/attempt-1')
        self.assertEqual(self.scan()[1], 2)


class LoadEvidenceFeedbackTests(unittest.TestCase):
    setUp = FeedbackScanTest.setUp
    review = FeedbackScanTest.review
    scan = FeedbackScanTest.scan

    def indexed_evidence(self, code='MANDATORY_MISSING'):
        from test_load_receipt import ReceiptProtocolTests, ROOT
        import hashlib
        fixture = ReceiptProtocolTests()
        fixture.setUp()
        payload, receipt = fixture.fixture()
        review = self.review('reviews/BE-01/attempt-1', [
            {'id': 'F1', 'level': 'p2', 'problem': '변수명 축약', 'file': 'Example.kt'}])
        evidence = review.parent / 'load-contract'
        evidence.mkdir()
        source_pins = {s['id']: s['sha256'] for s in receipt['sources']}
        if code == 'MANDATORY_MISSING':
            payload = payload[:receipt['sources'][-2]['end']]
            receipt['sources'].pop()
        elif code == 'BODY_TAMPER':
            replacement = b'X' * len(fixture.body)
            payload = payload.replace(fixture.body, replacement, 1)
            receipt['body_sha256'] = hashlib.sha256(replacement).hexdigest()
        receipt['payload_sha256'] = hashlib.sha256(payload).hexdigest()
        for name, raw in (('body.txt', fixture.body), ('context.json', fixture.context),
                          ('task-spec.txt', payload)):
            (evidence / name).write_bytes(raw)
        (evidence / 'receipt.json').write_text(json.dumps(receipt))
        source_dir = evidence / 'sources'
        source_dir.mkdir()
        for relative in fixture.source_paths:
            (source_dir / Path(relative).name).write_bytes((ROOT / relative).read_bytes())
        verification = {'exit': 2, 'code': code,
                        'missingSourceIds': ['private-pipeline-ops'] if code == 'MANDATORY_MISSING' else [],
                        'payload_sha256': hashlib.sha256(payload).hexdigest(),
                        'context_sha256': hashlib.sha256(fixture.context).hexdigest(),
                        'body_sha256': hashlib.sha256(fixture.body).hexdigest(),
                        'source_sha256': source_pins,
                        'paths': {'payload': 'task-spec.txt', 'context': 'context.json',
                                  'body': 'body.txt', 'sources': 'sources'}}
        (evidence / 'verification.json').write_text(json.dumps(verification))
        index = self.run / 'load-index.json'
        index.write_text(json.dumps({'attempts': [{'node': 'BE-01', 'attempt': 1,
                          'findingIds': ['F1'], 'directory': str(evidence)}]}))
        return index

    def test_missing_manifest_combined_tampering_stays_unknown(self):
        import hashlib
        for kind in ('manifest', 'body', 'offset', 'source', 'tail'):
            with self.subTest(kind=kind):
                index = self.indexed_evidence()
                evidence = self.run / 'reviews/BE-01/attempt-1/load-contract'
                receipt = json.loads((evidence / 'receipt.json').read_text())
                payload = (evidence / 'task-spec.txt').read_bytes()
                if kind in ('manifest', 'body'):
                    from test_load_receipt import ReceiptProtocolTests
                    fixture = ReceiptProtocolTests()
                    fixture.setUp()
                    payload, _ = fixture.fixture()
                if kind == 'body':
                    start, end = receipt['body']['start'], receipt['body']['end']
                    payload = payload[:start] + b'X' * (end - start) + payload[end:]
                elif kind == 'offset':
                    receipt['sources'][0]['start'] += 1
                elif kind == 'source':
                    start = receipt['sources'][0]['start']
                    payload = payload[:start] + b'X' + payload[start + 1:]
                elif kind == 'tail':
                    payload += b'unexpected tail'
                receipt['payload_sha256'] = hashlib.sha256(payload).hexdigest()
                verification = json.loads((evidence / 'verification.json').read_text())
                verification['payload_sha256'] = receipt['payload_sha256']
                (evidence / 'task-spec.txt').write_bytes(payload)
                (evidence / 'receipt.json').write_text(json.dumps(receipt))
                (evidence / 'verification.json').write_text(json.dumps(verification))
                rows, _ = FEEDBACK['scan'](self.run, 2, load_evidence_index=index)
                self.assertEqual(rows[0]['evidenceStatus'], 'unknown')
            self.temporary.cleanup()
            self.setUp()

    def test_indexed_actual_missing_block_confirms_only_linked_finding(self):
        index = self.indexed_evidence()
        review = self.run / 'reviews/BE-01/attempt-1/result.json'
        document = json.loads(review.read_text())
        document['findings'].append({'id': 'F2', 'level': 'p2', 'problem': '레이어 위반', 'file': 'Other.kt'})
        review.write_text(json.dumps(document))
        rows, total = FEEDBACK['scan'](self.run, 2, load_evidence_index=index)
        self.assertEqual(total, 2)
        self.assertEqual(rows[1].get('evidenceStatus'), 'unknown')
        self.assertEqual(rows[0]['count'], 1)
        self.assertEqual(rows[0]['status'], 'ok')
        self.assertEqual(rows[0].get('evidenceStatus'), 'confirmed')
        self.assertTrue(rows[0].get('attempts'))
        self.assertEqual(rows[0]['attempts'][0]['findingIds'], ['F1'])

    def test_cli_index_option_reaches_actual_scan_output(self):
        index = self.indexed_evidence()
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = FEEDBACK['main'](['harness-feedback', 'scan', '--json',
                                     '--load-evidence-index', str(index), str(self.run)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['classes'][0].get('evidenceStatus'), 'confirmed')

    def test_indexed_tamper_never_confirms(self):
        index = self.indexed_evidence('BODY_TAMPER')
        rows, total = FEEDBACK['scan'](self.run, 2, load_evidence_index=index)
        self.assertEqual(total, 1)
        self.assertEqual(rows[0].get('evidenceStatus'), 'unknown')

    def test_indexed_incomplete_originals_stay_unknown(self):
        index = self.indexed_evidence()
        (self.run / 'reviews/BE-01/attempt-1/load-contract/body.txt').unlink()
        rows, _ = FEEDBACK['scan'](self.run, 2, load_evidence_index=index)
        self.assertEqual(rows[0].get('evidenceStatus'), 'unknown')

    def test_index_outside_run_or_duplicate_attempt_rejected(self):
        index = self.indexed_evidence()
        data = json.loads(index.read_text())
        for kind in ('outside', 'duplicate', 'unlinked'):
            changed = json.loads(json.dumps(data))
            if kind == 'outside':
                changed['attempts'][0]['directory'] = str(self.run.parent)
            elif kind == 'duplicate':
                changed['attempts'].append(changed['attempts'][0])
            else:
                changed['attempts'][0]['findingIds'] = ['unlinked']
            index.write_text(json.dumps(changed))
            with self.subTest(kind=kind):
                with self.assertRaises(ValueError):
                    FEEDBACK['scan'](self.run, 2, load_evidence_index=index)

    def test_missing_prompt_attempt_unknown_aggregate_suspected(self):
        for ticket in ('BE-01', 'BE-02'):
            self.review(f'reviews/{ticket}/attempt-1')
        rows, total = self.scan()
        self.assertEqual(total, 2)
        self.assertEqual(rows[0]['status'], 'LOAD_MISS')
        self.assertTrue(rows[0]['repeated'])
        self.assertEqual(rows[0].get('evidenceStatus'), 'suspected')
        self.assertEqual([a['evidenceStatus'] for a in rows[0]['attempts']],
                         ['unknown', 'unknown'])

    def test_single_missing_prompt_is_unknown(self):
        self.review('reviews/BE-01/attempt-1')
        rows, total = self.scan()
        self.assertEqual(total, 1)
        self.assertFalse(rows[0]['repeated'])
        self.assertEqual(rows[0].get('evidenceStatus'), 'unknown')

    def test_scan_preserves_legacy_ledger_reviews_and_max_one_state(self):
        self.review('reviews/BE-01/attempt-1')
        self.review('reviews/BE-02/attempt-1')
        (self.run / 'FINDINGS-LEDGER.md').write_text('기존 LOAD_MISS ledger\n')
        (self.run / 'state.json').write_text('{"review_count": 1, "review_max": 1}')
        before = {str(path): path.read_bytes() for path in self.run.rglob('*') if path.is_file()}
        rows, total = self.scan()
        self.assertEqual(total, 2)
        self.assertEqual(rows[0]['status'], 'LOAD_MISS')
        self.assertEqual(before, {str(path): path.read_bytes() for path in self.run.rglob('*') if path.is_file()})

    def test_unindexed_tamper_claim_cannot_confirm(self):
        review = self.review('reviews/BE-01/attempt-1')
        evidence = review.parent / 'load-contract'
        evidence.mkdir()
        (evidence / 'verification.json').write_text(json.dumps({
            'exit': 2, 'code': 'BODY_TAMPER', 'evidenceStatus': 'confirmed'}))
        rows, total = self.scan()
        self.assertEqual(total, 1)
        self.assertEqual(rows[0]['status'], 'ok')
        self.assertEqual(rows[0].get('evidenceStatus'), 'unknown')


class HarnessResult(unittest.TextTestResult):
    def addSuccess(self, test):
        super().addSuccess(test)
        print(f"  ok   {test.id()}")


if __name__ == '__main__':
    unittest.main(testRunner=unittest.TextTestRunner(resultclass=HarnessResult))
