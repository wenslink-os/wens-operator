"""Verify that optimized preflight is bound to freshly reread receipt content."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError, canonical, digest
from operator_core.workflow import run_flow


class IncrementalChainTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.engine = Engine(tmp.name)

    def seed(self, count=5):
        for i in range(count):
            self.engine.record('seed', 'list_files', 'verified', {'names': [str(i)]})
        self.engine.history()

    def test_valid_append_hashes_only_suffix_but_history_hashes_all(self):
        self.seed()
        other = Engine(self.engine.root)
        last = other.record('external', 'list_files', 'verified', {})
        with patch('operator_core.core.digest', wraps=digest) as hashed:
            self.assertEqual(self.engine._receipt_tail(), last['hash'])
            self.assertEqual(hashed.call_count, 1)
            hashed.reset_mock()
            self.assertEqual(len(self.engine.history()), 6)
            self.assertEqual(hashed.call_count, 6)

    def test_preflight_reuses_only_exact_content(self):
        self.seed()
        with patch('operator_core.core.digest', wraps=digest) as hashed:
            self.engine._receipt_tail()
            hashed.assert_not_called()
        p = self.engine.audit
        info = p.stat()
        p.write_text(p.read_text(encoding='utf-8').replace('"status": "verified"', '"status": "changed!"', 1), encoding='utf-8')
        os.utime(p, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaises(OperatorError):
            run_flow(self.engine, 'note blocked.txt: x', approved=True)
        self.assertFalse((self.engine.files/'blocked.txt').exists())

    def test_valid_prefix_with_invalid_suffix_refused(self):
        self.seed()
        row = {'action':'list_files','status':'verified','run':'bad','time_ns':0,'evidence':{},'prev':'0'*64}
        row['hash'] = digest(canonical(row))
        with self.engine.audit.open('a', encoding='utf-8') as f:
            f.write(json.dumps(row)+'\n')
        with self.assertRaises(OperatorError):
            self.engine._receipt_tail()
        self.assertIsNone(self.engine._verified_audit)

    def test_incomplete_line_boundary_cannot_reuse_prefix(self):
        self.seed(1)
        p = self.engine.audit
        p.write_text(p.read_text(encoding='utf-8').rstrip('\n'), encoding='utf-8')
        self.engine.history()
        with p.open('a', encoding='utf-8') as f:
            f.write('{}\n')
        with self.assertRaises(OperatorError):
            self.engine._receipt_tail()

    def test_valid_truncation_recomputes_tail(self):
        self.seed()
        p = self.engine.audit
        lines = p.read_text(encoding='utf-8').splitlines()
        p.write_text(lines[0]+'\n', encoding='utf-8')
        self.assertEqual(self.engine._receipt_tail(), json.loads(lines[0])['hash'])
        self.assertEqual(len(self.engine.history()),1)

    def test_prefix_cache_remains_bounded(self):
        self.seed()
        other = Engine(self.engine.root)
        other.record('big', 'list_files', 'verified', {'names':['x'*70000]})
        self.engine._receipt_tail()
        self.assertIsNone(self.engine._verified_audit)

    def test_listing_regular_files_only(self):
        p = self.engine.files
        (p/'valid.txt').write_text('x')
        (p/'folder').mkdir()
        try:
            (p/'link.txt').symlink_to(p/'valid.txt')
            (p/'missing.txt').symlink_to(p/'absent.txt')
            (p/'link-dir').symlink_to(p/'folder',target_is_directory=True)
        except (OSError,NotImplementedError):
            self.skipTest('Symlinks unavailable')
        result=run_flow(self.engine,'list files',approved=True)
        self.assertEqual(result['receipts'][0]['evidence']['names'],['valid.txt'])
