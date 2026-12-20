"""Bounded I/O regression tests: stale sizes, limits, symlinks and intact receipts."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from operator_core.bounded_io import read_bounded
from operator_core.core import Engine, OperatorError
from operator_core.filesearch import search
from operator_core.workflow import run_flow
from operator_core.audit import verify_receipts


class IOOptimizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.engine=Engine(self.tmp.name)

    def test_stale_size_hint_reads_entire_file(self):
        p=self.engine.files/'a.txt'; p.write_bytes(b'abcdefghij')
        for hint in (0,1,5,10,1000):
            with self.subTest(hint=hint): self.assertEqual(read_bounded(p,10,hint),b'abcdefghij')

    def test_sentinel_enforces_limit_when_file_grows(self):
        p=self.engine.files/'a.txt'; p.write_bytes(b'x'*30)
        self.assertEqual(read_bounded(p,10,1),b'x'*11)
        self.assertEqual(read_bounded(p,10,30),b'x'*11)

    def test_empty_file_and_zero_limit(self):
        p=self.engine.files/'a.txt'; p.write_bytes(b'')
        self.assertEqual(read_bounded(p,0,0),b'')
        p.write_bytes(b'x'); self.assertEqual(read_bounded(p,0,0),b'x')

    def test_single_metadata_query_for_audit(self):
        run_flow(self.engine,'list files',approved=True)
        expected=self.engine.audit.read_text(encoding='utf-8')
        original=Path.lstat
        calls=[]
        def tracked(path):
            if path==self.engine.audit: calls.append(path)
            return original(path)
        with patch.object(Path,'lstat',tracked): self.assertEqual(self.engine._read_audit(),expected)
        self.assertEqual(len(calls),1)

    def test_broken_audit_symlink_refused(self):
        try: self.engine.audit.symlink_to(self.engine.root/'missing.jsonl')
        except (OSError,NotImplementedError): self.skipTest('Symlinks unavailable')
        with self.assertRaises(OperatorError): self.engine.history()

    def test_audit_directory_refused(self):
        self.engine.audit.mkdir()
        with self.assertRaises(OperatorError): self.engine.history()

    def test_content_search_filters_binary_unicode_and_size(self):
        files=self.engine.files
        (files/'valid.txt').write_bytes('Straße needle'.encode())
        (files/'binary.txt').write_bytes(b'needle\0')
        (files/'invalid.txt').write_bytes(b'needle\xff')
        (files/'large.txt').write_bytes(b'needle'+b'x'*262144)
        (files/'boundary.txt').write_bytes(b'needle'+b'x'*(262144-6))
        result=search(self.engine,'NEEDLE',content=True)
        self.assertEqual(result['names'],['boundary.txt','valid.txt'])
        self.assertEqual(result['skipped'],3)
        self.assertEqual(search(self.engine,'STRASSE',content=True)['names'],['valid.txt'])

    def test_symlink_content_not_read(self):
        outside=self.engine.root/'external.txt'; outside.write_text('needle')
        try: (self.engine.files/'link.txt').symlink_to(outside)
        except (OSError,NotImplementedError): self.skipTest('Symlinks unavailable')
        self.assertEqual(search(self.engine,'needle',content=True)['names'],[])

    def test_copy_and_outcome_still_verify_actual_bytes(self):
        r=run_flow(self.engine,'note a.txt: hello\ncopy file a.txt b.txt',approved=True)
        self.assertEqual(r['status'],'verified')
        self.assertTrue(r['verification']['files_intact'])
        self.assertEqual((self.engine.files/'b.txt').read_bytes(),b'hello')
        (self.engine.files/'b.txt').write_bytes(b'changed')
        self.assertFalse(verify_receipts(self.engine,r['receipts'])['files_intact'])

    def test_file_growth_past_copy_bound_refused(self):
        src=self.engine.files/'a.txt'; src.write_bytes(b'x')
        from operator_core import workflow
        original=workflow.read_bounded
        def grow(path,limit,hint):
            with path.open('r+b') as f: f.truncate(limit+1)
            return original(path,limit,hint)
        with patch.object(workflow,'read_bounded',grow):
            result=run_flow(self.engine,'copy file a.txt b.txt',approved=True)
        self.assertEqual(result['status'],'uncertain')
        self.assertFalse((self.engine.files/'b.txt').exists())

    def test_missing_source_no_destination(self):
        result=run_flow(self.engine,'copy file a.txt b.txt',approved=True)
        self.assertNotEqual(result['status'],'verified')
        self.assertFalse((self.engine.files/'b.txt').exists())
