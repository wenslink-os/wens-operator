"""Optional user-hosted local LLM fallback; never used unless explicitly enabled."""
import json
import urllib.request
from .core import OperatorError, parse_command, validate

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise OperatorError('Local server redirects are refused.')

def plan_command(command, port=None, model='local'):
    try:
        return parse_command(command), 'rules', 0
    except OperatorError:
        if port is None or command.strip().startswith('['): raise
    if not 1 <= port <= 65535 or len(command.encode('utf-8'))>8192: raise OperatorError('Invalid local planner configuration or command too long.')
    schema='Return ONLY a JSON array of 1 to 20 actions. Allowed exact objects: {"action":"write_note","name":"note.txt","text":"text"}, {"action":"check_file","name":"note.txt"}, {"action":"list_files"}, {"action":"open_url","url":"https://example.com"}, {"action":"open_app","app":"editor"} (editor or calculator). No extra fields. Do not invent unsupported actions. Return [] for unsupported requests.'
    body=json.dumps({'model':model,'temperature':0,'max_tokens':1024,'messages':[{'role':'system','content':schema},{'role':'user','content':command}]}).encode()
    req=urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions',data=body,headers={'Content-Type':'application/json'},method='POST')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open(req,timeout=30) as response:
            raw=response.read(512*1024+1)
        if len(raw)>512*1024: raise OperatorError('Local planner response too large.')
        result=json.loads(raw); plan=validate(json.loads(result['choices'][0]['message']['content']))
        usage=result.get('usage',{}); tokens=usage.get('total_tokens')
        return plan,'local-model', tokens if type(tokens) is int and tokens>=0 else None
    except (OSError,ValueError,TypeError,KeyError,IndexError) as e: raise OperatorError('Local planner unavailable or returned invalid JSON.') from e
