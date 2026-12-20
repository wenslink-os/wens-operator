"""Regression tests for verified receipt-tail reuse and read-only listing."""
import os
import tempfile
import unittest
from unittest.mock import patch

from operator_core.core import Engine, OperatorError
from operator_core.workflow import run_flow


class PerformanceGuards(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.engine=Engine(self.tmp.name)

    def seed(self):
        return run_flow(self.engine,'list files',approved=True)

    def test_exact_snapshot_reuses_tail_but_final_history_revalidates(self):
        result=self.seed()
        with patch.object(self.engine,'_verify_audit',wraps=self.engine._verify_audit) as verify:
            row=self.engine.record('next','list_files','verified',{'names':[]})
            self.assertEqual(row['prev'],result['receipts'][0]['hash'])
            verify.assert_not_called()
            self.assertEqual(len(self.engine.history()),2)
            verify.assert_called_once()

    def test_same_size_and_mtime_tamper_refuses_append(self):
        self.seed()
        before=self.engine.audit.stat()
        text=self.engine.audit.read_text(encoding='utf-8')
        changed=text.replace('"status": "verified"','"status": "changed!"',1)
        self.assertEqual(len(changed),len(text))
        self.engine.audit.write_text(changed,encoding='utf-8')
        os.utime(self.engine.audit,ns=(before.st_atime_ns,before.st_mtime_ns))
        with self.assertRaises(OperatorError):
            self.engine.record('next','list_files','verified',{})
        self.assertEqual(self.engine.audit.read_text(encoding='utf-8'),changed)

    def test_mutated_returned_rows_do_not_affect_cached_tail(self):
        first=self.seed()['receipts'][0]
        rows=self.engine.history(); rows[-1]['hash']='0'*64
        row=self.engine.record('next','list_files','verified',{})
        self.assertEqual(row['prev'],first['hash'])
        self.assertEqual(len(self.engine.history()),2)

    def test_external_valid_append_uses_new_tail(self):
        self.seed()
        other=Engine(self.engine.root)
        added=other.record('external','list_files','verified',{})
        row=self.engine.record('next','list_files','verified',{})
        self.assertEqual(row['prev'],added['hash'])
        self.assertEqual(len(self.engine.history()),3)

    def test_malformed_suffix_refused(self):
        self.seed()
        with self.engine.audit.open('a',encoding='utf-8') as f: f.write('{invalid\n')
        with self.assertRaises(OperatorError):
            self.engine.record('next','list_files','verified',{})

    def test_large_snapshot_not_retained(self):
        self.engine.record('big','list_files','verified',{'names':['x'*70000]})
        self.engine.history()
        self.assertIsNone(self.engine._verified_audit)
        self.engine.record('next','list_files','verified',{})
        self.assertEqual(len(self.engine.history()),2)

    def test_symlink_replacement_rejected(self):
        self.seed()
        outside=self.engine.root/'external.jsonl'
        self.engine.audit.rename(outside)
        try: self.engine.audit.symlink_to(outside)
        except (OSError,NotImplementedError): self.skipTest('Symlinks unavailable')
        with self.assertRaises(OperatorError): self.engine.record('next','list_files','verified',{})

    def test_listing_excludes_directories_and_symlinks(self):
        (self.engine.files/'a.txt').write_text('a')
        (self.engine.files/'B.txt').write_text('b')
        (self.engine.files/'directory').mkdir()
        try: (self.engine.files/'link.txt').symlink_to(self.engine.files/'a.txt')
        except (OSError,NotImplementedError): pass
        r=self.seed()
        self.assertEqual(r['receipts'][0]['evidence']['names'],['B.txt','a.txt'])

    def test_fsync_retained_for_each_receipt(self):
        with patch('operator_core.core.os.fsync',wraps=os.fsync) as sync:
            result=run_flow(self.engine,'list files\nlist files',approved=True)
        self.assertEqual(result['status'],'verified')
        self.assertEqual(sync.call_count,2)

    def test_tamper_after_preflight_blocks_receipt(self):
        self.seed()
        def emit(message):
            if message.startswith('1/'):
                self.engine.audit.write_text('bad\n',encoding='utf-8')
        result=run_flow(self.engine,'list files',approved=True,emit=emit)
        self.assertEqual(result['status'],'uncertain')
        self.assertEqual(result['receipts'],[])
