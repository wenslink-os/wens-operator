import json, unittest
from unittest.mock import patch, MagicMock
from operator_core.core import OperatorError
from operator_core.planner import plan_command

class PlannerTests(unittest.TestCase):
    def test_rules_never_call_model(self):
        with patch('urllib.request.build_opener') as op:
            self.assertEqual(plan_command('list files',8080)[1:],('rules',0)); op.assert_not_called()
    def test_unknown_without_opt_in(self):
        with self.assertRaises(OperatorError): plan_command('unrecognized')
    def test_local_response(self):
        response=MagicMock(); response.__enter__.return_value.read.return_value=json.dumps({'choices':[{'message':{'content':'[{"action":"list_files"}]'}}],'usage':{'total_tokens':12}}).encode()
        with patch('urllib.request.build_opener') as op:
            op.return_value.open.return_value=response
            plan,route,tokens=plan_command('show my workspace',8080); self.assertEqual((route,tokens),('local-model',12)); self.assertEqual(plan,[{'action':'list_files'}])
    def test_model_cannot_add_shell_action(self):
        response=MagicMock(); response.__enter__.return_value.read.return_value=json.dumps({'choices':[{'message':{'content':'[{"action":"shell"}]'}}]}).encode()
        with patch('urllib.request.build_opener') as op:
            op.return_value.open.return_value=response
            with self.assertRaises(OperatorError): plan_command('unsupported request',8080)
