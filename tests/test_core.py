import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from operator_core.core import Engine, OperatorError, parse_command, validate

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.engine=Engine(self.tmp.name)
    def run_action(self,cmd): return self.engine.execute(parse_command(cmd),approved=True)
    def test_preview_does_not_write(self):
        result=self.engine.execute(parse_command('note hello.txt: hello'))
        self.assertEqual(result['status'],'preview'); self.assertFalse((self.engine.files/'hello.txt').exists())
    def test_note_verify_and_check(self):
        r=self.run_action('\u099f\u09cb\u0995\u09be assam.txt: \u0985\u09b8\u09ae\u09c0\u09af\u09bc\u09be'); self.assertEqual(r['status'],'verified')
        c=self.run_action('check assam.txt'); self.assertEqual(c['receipts'][0]['evidence']['sha256'],r['receipts'][0]['evidence']['sha256'])
    def test_no_overwrite(self):
        self.run_action('note a.txt: first'); self.assertEqual(self.run_action('note a.txt: second')['status'],'failed'); self.assertEqual((self.engine.files/'a.txt').read_text(),'first')
    def test_traversal_and_reserved(self):
        for n in ['../x','C:/x','a/b','NUL.txt','abc.','..']:
            with self.subTest(n=n),self.assertRaises(OperatorError): parse_command('note '+n+': x')
    def test_unknown_action(self):
        with self.assertRaises(OperatorError): validate([{'action':'shell','command':'echo hi'}])
    def test_wrong_fields(self):
        with self.assertRaises(OperatorError): validate([{'action':'list_files','extra':1}])
    def test_unsafe_url(self):
        for u in ['file:///tmp/x','https://someone:secret@example.com','http://example.com']:
            with self.subTest(u=u),self.assertRaises(OperatorError): validate([{'action':'open_url','url':u}])
    def test_browser_dispatch_is_not_verified(self):
        with patch('webbrowser.open',return_value=True): self.assertEqual(self.run_action('open https://example.com')['status'],'dispatched')
    def test_rollback(self):
        r=self.run_action('note a.txt: hello'); self.engine.rollback(r['run'],approved=True); self.assertFalse((self.engine.files/'a.txt').exists()); self.assertEqual(len(self.engine.history()),2)
    def test_changed_file_rollback_refused(self):
        r=self.run_action('note a.txt: hello'); (self.engine.files/'a.txt').write_text('changed')
        with self.assertRaises(OperatorError): self.engine.rollback(r['run'],approved=True)
    def test_chain_tamper(self):
        self.run_action('list files'); row=json.loads(self.engine.audit.read_text()); row['status']='changed'; self.engine.audit.write_text(json.dumps(row)+'\n')
        with self.assertRaises(OperatorError): self.engine.history()
    def test_stops_after_failure(self):
        self.run_action('note a.txt: existing'); r=self.engine.execute([{'action':'write_note','name':'a.txt','text':'new'},{'action':'write_note','name':'b.txt','text':'new'}],approved=True)
        self.assertEqual(r['status'],'failed'); self.assertFalse((self.engine.files/'b.txt').exists())
    def test_receipt_does_not_include_note_text(self):
        self.run_action('note a.txt: confidential-information'); self.assertNotIn('confidential-information',self.engine.audit.read_text())
    def test_symlink_refused(self):
        outside=Path(self.tmp.name)/'outside'; outside.write_text('unchanged'); link=self.engine.files/'link.txt'
        try: link.symlink_to(outside)
        except (OSError,NotImplementedError): self.skipTest('Symlinks unavailable')
        self.assertEqual(self.run_action('check link.txt')['status'],'failed')
    def test_no_rollback_without_approval(self):
        r=self.run_action('note a.txt: first')
        with self.assertRaises(OperatorError): self.engine.rollback(r['run'])
