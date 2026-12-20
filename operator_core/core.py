from __future__ import annotations
import hashlib, json, os, re, sys, time, uuid, webbrowser
import subprocess
import stat
from pathlib import Path
from urllib.parse import urlsplit
from .locales import command_alias

class OperatorError(Exception):
    pass

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z')
RESERVED = {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}

def name_ok(name):
    if not isinstance(name,str) or not NAME.fullmatch(name) or name.endswith('.') or name.split('.')[0].upper() in RESERVED:
        raise OperatorError('Invalid filename. Use a simple ASCII filename, without paths.')
    return name

WINDOWS_EXTRA_APPS = {
    "character map": "charmap.exe",
    "system information": "msinfo32.exe",
    "task manager": "Taskmgr.exe",
}
WINDOWS_FIXED_APPS = {"editor":"notepad.exe", "calculator":"calc.exe", **WINDOWS_EXTRA_APPS}
ALLOWED_APPS = frozenset(("editor","calculator","paint","workspace", *WINDOWS_EXTRA_APPS))


def validate(plan):
    if type(plan) is not list or not 1 <= len(plan) <= 20:
        raise OperatorError('Plan must contain 1–20 actions.')
    fields = {'write_note': {'action','name','text'}, 'check_file': {'action','name'}, 'list_files': {'action'}, 'open_url': {'action','url'}, 'open_app': {'action','app'}}
    for item in plan:
        if type(item) is not dict or type(item.get('action')) is not str or item['action'] not in fields or set(item) != fields[item['action']]:
            raise OperatorError('Unknown or malformed action.')
        a = item['action']
        if 'name' in item: name_ok(item['name'])
        if a == 'write_note' and (not isinstance(item['text'],str) or len(item['text'].encode('utf-8')) > 65536):
            raise OperatorError('Note must be text of at most 64 KiB.')
        if a == 'open_url':
            url = item['url']
            if not isinstance(url,str) or len(url)>2048 or '\\' in url or any(c.isspace() or ord(c)<32 for c in url): raise OperatorError('Invalid URL.')
            try:
                p = urlsplit(url)
                _ = p.port
            except ValueError as e: raise OperatorError('Invalid URL.') from e
            if p.scheme != 'https' or not p.hostname or p.username or p.password: raise OperatorError('Only HTTPS URLs without credentials are allowed.')
        if a == 'open_app' and (type(item['app']) is not str or item['app'] not in ALLOWED_APPS): raise OperatorError('Application is not allowlisted.')
    return plan

def parse_command(command):
    command = command_alias(command.strip())
    if command.startswith('['):
        try: return validate(json.loads(command))
        except json.JSONDecodeError as e: raise OperatorError(f'Invalid JSON: {e.msg}') from e
    if command.casefold() == 'list files': return [{'action':'list_files'}]
    m = re.fullmatch(r'note\s+(\S+)\s*:\s*([\s\S]*)',command,re.I)
    if m: return validate([{'action':'write_note','name':m[1],'text':m[2]}])
    m = re.fullmatch(r'check\s+(\S+)',command,re.I)
    if m: return validate([{'action':'check_file','name':m[1]}])
    m = re.fullmatch(r'open\s+(https://\S+)',command,re.I)
    if m: return validate([{'action':'open_url','url':m[1]}])
    if command.casefold() == 'open editor': return [{'action':'open_app','app':'editor'}]
    if command.casefold() == 'open calculator': return [{'action':'open_app','app':'calculator'}]
    if command.casefold() == 'open paint': return [{'action':'open_app','app':'paint'}]
    if command.casefold() == 'open workspace': return [{'action':'open_app','app':'workspace'}]
    if command.casefold().startswith('open ') and command.casefold()[5:] in WINDOWS_EXTRA_APPS:
        return [{'action':'open_app','app':command.casefold()[5:]}]
    raise OperatorError('Unsupported command. Use note, check, list files, open https://, open editor, or a JSON plan.')

PAINT_APP_ID = "Microsoft.Paint_8wekyb3d8bbwe!App"


def windows_launch_command(app, system, workspace):
    """Resolve only fixed, allowlisted Windows launch targets before dispatch."""
    system = Path(system)
    if not system.is_absolute():
        raise OperatorError("Windows application launch: invalid SystemRoot.")
    if app in WINDOWS_FIXED_APPS:
        target=system / "System32" / WINDOWS_FIXED_APPS[app]
        if not target.is_file():
            raise OperatorError("Windows application launch: fixed executable missing.")
        return [str(target)], "fixed_system_executable"
    if app == "paint":
        legacy = system / "System32" / "mspaint.exe"
        if legacy.is_file():
            return [str(legacy)], "legacy_executable"
    if app not in ("paint", "workspace"):
        raise OperatorError("Windows application launch: unsupported app.")
    explorer = system / "explorer.exe"
    if not explorer.is_file():
        raise OperatorError("Windows application launch: Explorer executable missing.")
    if app == "paint":
        # Fixed Microsoft package identity; never accept an arbitrary shell target.
        return [str(explorer), "shell:AppsFolder\\" + PAINT_APP_ID], "packaged_paint"
    if not workspace.is_dir() or workspace.is_symlink():
        raise OperatorError("Windows application launch: workspace directory missing or unsafe.")
    return [str(explorer), str(workspace)], "workspace_explorer"


# Cache only a bounded, fully verified text snapshot, never mutable receipt rows.
_AUDIT_CACHE_LIMIT = 65536


class Engine:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True,exist_ok=True)
        self.files = self.root/'files'; self.files.mkdir(exist_ok=True)
        self.audit = self.root/'receipts.jsonl'
        self._verified_audit = None
        if self.files.is_symlink() or self.audit.is_symlink(): raise OperatorError('Symlinks are not allowed in operator storage.')
    def path(self,name):
        p = self.files/name_ok(name)
        if p.is_symlink(): raise OperatorError('Symlink targets are not allowed.')
        return p
    def _read_audit(self):
        # One non-following metadata query replaces is_symlink + exists.
        # Missing audit is empty; permission errors and non-regular files fail closed.
        try:
            info = self.audit.lstat()
        except FileNotFoundError:
            return ''
        if stat.S_ISLNK(info.st_mode): raise OperatorError('Audit symlink refused.')
        if not stat.S_ISREG(info.st_mode): raise OperatorError('Audit must be a regular file.')
        try:
            return self.audit.read_text(encoding='utf-8')
        except UnicodeError as exc:
            raise OperatorError('Receipt chain is malformed.') from exc
    def _verify_audit(self,text, *, prefix='', previous='0'*64):
        # Only the exact, already-verified prefix may be supplied by _receipt_tail.
        result=[]; prev=previous
        try:
            for line in text.splitlines():
                row=json.loads(line); h=row.pop('hash')
                if row['prev'] != prev or digest(canonical(row)) != h: raise OperatorError('Receipt chain verification failed.')
                row['hash']=h; result.append(row); prev=h
        except (ValueError,KeyError,TypeError,AttributeError) as e: raise OperatorError('Receipt chain is malformed.') from e
        self._verified_audit=(prefix+text,prev) if len(prefix)+len(text)<=_AUDIT_CACHE_LIMIT else None
        return result,prev
    def history(self):
        # Always decode and verify all rows for public history and final proof.
        text=self._read_audit()
        result,_=self._verify_audit(text)
        return result
    def _receipt_tail(self):
        # Re-read all persisted text before every append. Only exact equality
        # with a previously validated snapshot permits reuse of its tail hash.
        # Timestamp, size and file identity do not stand in for content.
        text=self._read_audit()
        cached=self._verified_audit
        if cached is not None and text==cached[0]:
            return cached[1]
        self._verified_audit=None
        # Validate the new suffix only when the persisted, decoded prefix
        # is exactly unchanged and ends at a newline boundary.
        # Never infer integrity from size, timestamps or an incomplete line.
        if cached is not None and cached[0].endswith('\n') and text.startswith(cached[0]):
            prefix,previous=cached
            return self._verify_audit(text[len(prefix):],prefix=prefix,previous=previous)[1]
        return self._verify_audit(text)[1]
    def record(self,run,action,status,evidence):
        prev=self._receipt_tail(); row={'run':run,'time_ns':time.time_ns(),'action':action,'status':status,'evidence':evidence,'prev':prev}
        row['hash']=digest(canonical(row))
        with self.audit.open('a',encoding='utf-8') as out:
            out.write(json.dumps(row,ensure_ascii=False,sort_keys=True)+'\n'); out.flush(); os.fsync(out.fileno())
        return row
    def lock(self):
        from .locking import workspace_lock
        return workspace_lock(self.root)
    def execute(self,plan,approved=False):
        with self.lock():
            return self._execute(plan,approved)
    def _execute(self,plan,approved=False):
        validate(plan); self._receipt_tail()
        if not approved: return {'status':'preview','plan':plan,'side_effects':False}
        run=uuid.uuid4().hex; receipts=[]
        for item in plan:
            a=item['action']
            try:
                status,evidence=self.apply(item)
            except (OSError,OperatorError,ValueError) as e:
                receipts.append(self.record(run,a,'failed',{'error':type(e).__name__})); break
            receipts.append(self.record(run,a,status,evidence))
        status='failed' if any(r['status']=='failed' for r in receipts) else ('dispatched' if any(r['status']=='dispatched' for r in receipts) else 'verified')
        return {'run':run,'status':status,'receipts':receipts}
    def apply(self,item):
        a=item['action']
        if a=='write_note':
            p=self.path(item['name']); data=item['text'].encode('utf-8')
            with p.open('xb') as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            if p.read_bytes()!=data: raise OperatorError('Write verification failed.')
            return 'verified',{'name':p.name,'sha256':digest(data),'bytes':len(data)}
        if a=='check_file':
            p=self.path(item['name'])
            if not p.is_file(): raise OperatorError('File not found.')
            with p.open('rb') as f: h=hashlib.file_digest(f,'sha256').hexdigest()
            return 'verified',{'name':p.name,'sha256':h,'bytes':p.stat().st_size}
        if a=='list_files':
            with os.scandir(self.files) as entries:
                names=sorted(entry.name for entry in entries
                             if entry.is_file(follow_symlinks=False))
            return 'verified',{'names':names}
        if a=='open_url':
            if not webbrowser.open(item['url'],new=2): raise OperatorError('Browser dispatch failed.')
            return 'dispatched',{'kind':'browser','url_sha256':digest(item['url'].encode())}
        if a=='open_app':
            commands={'win32':{'editor':['notepad.exe'],'calculator':['calc.exe']},'darwin':{'editor':['open','-a','TextEdit'],'calculator':['open','-a','Calculator']},'linux':{'editor':['xdg-open',str(self.files)],'calculator':['gnome-calculator']}}
            cmd=commands.get(sys.platform,{}).get(item['app'])
            method = "executable"
            if sys.platform=='win32':
                system=Path(os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows")
                cmd, method=windows_launch_command(item['app'],system,self.files)
            if not cmd: raise OperatorError('Unsupported desktop or app.')
            if sys.platform=='linux' and item['app']=='editor':
                import shutil
                cmd=next(([x] for x in ('gedit','kate','mousepad','xed') if shutil.which(x)),None)
                if cmd is None: raise OperatorError('No supported editor installed.')
            try:
                options={"shell":False,"stdin":subprocess.DEVNULL,"stdout":subprocess.DEVNULL,"stderr":subprocess.DEVNULL}
                if sys.platform=="win32":
                    options["cwd"]=str(Path(cmd[0]).parent)
                subprocess.Popen(cmd,**options)
            except FileNotFoundError as exc:
                raise OperatorError(f"Application launch: {item['app']} target missing ({method}).") from exc
            except PermissionError as exc:
                raise OperatorError(f"Application launch: {item['app']} access denied ({method}).") from exc
            except OSError as exc:
                raise OperatorError(f"Application launch: {item['app']} dispatch failed ({method}, OS error {exc.errno}).") from exc
            return 'dispatched',{'app':item['app'],'launch_method':method}
        raise OperatorError('Unsupported action.')
    def rollback(self,run,approved=False):
        with self.lock():
            return self._rollback(run,approved)
    def _rollback(self,run,approved=False):
        if not approved: raise OperatorError('Rollback requires explicit approval.')
        history=self.history(); items=[r for r in history if r['run']==run and r['action']=='write_note' and r['status']=='verified']
        if not items: raise OperatorError('No verified note creations for this run.')
        if any(r['action']=='rollback' and r['evidence'].get('target_run')==run for r in history): raise OperatorError('Rollback already recorded.')
        for row in items:
            e=row['evidence']; p=self.path(e['name'])
            if not p.is_file() or digest(p.read_bytes())!=e['sha256']: raise OperatorError('Rollback refused: file missing or changed.')
        rid=uuid.uuid4().hex
        for row in reversed(items):
            p=self.path(row['evidence']['name']); p.unlink(); self.record(rid,'rollback','verified',{'target_run':run,'name':p.name,'sha256':row['evidence']['sha256']})
        return {'run':rid,'status':'verified','removed':[r['evidence']['name'] for r in items]}
