import argparse, json, sys
from . import __version__
from pathlib import Path
from .core import Engine, OperatorError
from .planner import plan_command

def main():
    p=argparse.ArgumentParser(description='WENS Operator: local, evidence-first actions')
    p.add_argument('--version',action='version',version=__version__)
    p.add_argument('--root',default=str(Path.home()/'.wens-operator'))
    sub=p.add_subparsers(dest='mode',required=True)
    run=sub.add_parser('run'); run.add_argument('command'); run.add_argument('--apply',action='store_true'); run.add_argument('--local-port',type=int); run.add_argument('--model',default='local')
    rb=sub.add_parser('rollback'); rb.add_argument('run'); rb.add_argument('--apply',action='store_true')
    sub.add_parser('history'); sub.add_parser('gui')
    flow=sub.add_parser('flow', help='Preview or run a reviewed sequence of commands')
    flow.add_argument('lines',nargs='+',help='One command per argument')
    flow.add_argument('--apply',action='store_true')
    draft=sub.add_parser('draft',help='Propose a workflow without executing')
    draft.add_argument('request')
    draft.add_argument('--local-port',type=int)
    draft.add_argument('--model',default='local')
    plan=sub.add_parser('plan',help='Preview a task with memory and effect warnings')
    plan.add_argument('request'); plan.add_argument('--local-port',type=int)
    plan.add_argument('--model',default='local')
    memo=sub.add_parser('memory',help='Manage explicit task aliases')
    memsub=memo.add_subparsers(dest='operation',required=True)
    rem=memsub.add_parser('remember'); rem.add_argument('request'); rem.add_argument('recording')
    rem.add_argument('--apply',action='store_true')
    memsub.add_parser('list')
    forget=memsub.add_parser('forget'); forget.add_argument('request')
    forget.add_argument('--apply',action='store_true')
    diagnosis=sub.add_parser('diagnose',help='Explain recorded outcomes without retrying')
    diagnosis.add_argument('--run')
    recovery=sub.add_parser('recover',help='Preview a read-only receipt follow-up')
    recovery.add_argument('--run')
    audit=sub.add_parser('audit',help='Verify receipt chain and recorded workspace file hashes')
    audit.add_argument('--run')
    runs=sub.add_parser('runs',help='List summaries of persistent workflow receipts')
    runs.add_argument('--limit',type=int,default=20)
    sub.add_parser('doctor',help='Inspect optional dependencies without running them')
    sub.add_parser('resources',help='Observe available system RAM and workspace disk')
    outcome=sub.add_parser('outcomes',help='Summarize verified receipt statuses')
    outcome.add_argument('--limit',type=int,default=20)
    rec=sub.add_parser('record',help='Save a complete workflow bound to its actual receipts')
    rec.add_argument('name'); rec.add_argument('--run',required=True)
    rec.add_argument('lines',nargs='+'); rec.add_argument('--apply',action='store_true')
    sub.add_parser('recordings')
    replay=sub.add_parser('replay',help='Preview or explicitly apply a saved recording')
    replay.add_argument('name'); replay.add_argument('--apply',action='store_true')
    sch=sub.add_parser('schedule',help='Persistent one-shot read-only jobs')
    schsub=sch.add_subparsers(dest='operation',required=True)
    add=schsub.add_parser('add'); add.add_argument('name'); add.add_argument('--at',required=True)
    add.add_argument('lines',nargs='+'); add.add_argument('--apply',action='store_true')
    schsub.add_parser('list'); schsub.add_parser('tick')
    cancel=schsub.add_parser('cancel'); cancel.add_argument('name'); cancel.add_argument('--apply',action='store_true')
    watch=schsub.add_parser('watch'); watch.add_argument('--interval',type=int,choices=range(1,301),default=10)
    desktop=sub.add_parser('desktop')
    desktop.add_argument('action',choices=['inspect','click','type'])
    desktop.add_argument('target',nargs='?',default='')
    desktop.add_argument('--window',required=True)
    desktop.add_argument('--expect')
    desktop.add_argument('--tesseract',default='tesseract')
    desktop.add_argument('--language',default='eng')
    desktop.add_argument('--delay',type=int,default=5)
    desktop.add_argument('--apply',action='store_true')
    task=sub.add_parser('task',help='Preview or apply a Windows Calculator expression')
    task.add_argument('command')
    task.add_argument('--window',default='Calculator')
    task.add_argument('--delay',type=int,choices=range(16),default=10)
    task.add_argument('--tesseract',default='tesseract')
    task.add_argument('--language',default='eng')
    task.add_argument('--apply',action='store_true')
    voice=sub.add_parser('voice')
    voice.add_argument('--model-dir',required=True)
    voice.add_argument('--wav')
    voice.add_argument('--seconds',type=int,default=5)
    voice.add_argument('--device',type=int,help='Optional microphone device index')
    voice.add_argument('--commands',action='store_true',help='Use a restricted English command vocabulary')
    voice.add_argument('--speech-language',choices=['en','as'],default='en')
    args=p.parse_args()
    try:
        engine=Engine(args.root)
        if args.mode=='gui':
            from .gui import launch
            launch(engine); return 0
        if args.mode=='flow':
            from .workflow import run_flow
            result=run_flow(engine,'\n'.join(args.lines),approved=args.apply,emit=lambda m:print(m,file=sys.stderr,flush=True))
        elif args.mode=='doctor':
            from .doctor import inspect_dependencies
            result=inspect_dependencies(engine)
        elif args.mode=='resources':
            from .resources import snapshot
            result=snapshot(engine.root)
        elif args.mode=='outcomes':
            from .operations import outcomes
            result=outcomes(engine,args.limit)
        elif args.mode=='record':
            from .operations import record_flow
            result=record_flow(engine,args.name,'\n'.join(args.lines),args.run,approved=args.apply)
        elif args.mode=='recordings':
            from .operations import recordings
            result={'status':'observed','recordings':recordings(engine)}
        elif args.mode=='replay':
            from .operations import recording_source
            from .workflow import run_flow
            result=run_flow(engine,recording_source(engine,args.name),approved=args.apply,
                            emit=lambda m:print(m,file=sys.stderr,flush=True))
        elif args.mode=='schedule':
            from .operations import schedule_add, schedule_cancel, schedule_tick, schedules
            if args.operation=='add':
                result=schedule_add(engine,args.name,args.at,'\n'.join(args.lines),approved=args.apply)
            elif args.operation=='list':
                result={'status':'observed','jobs':schedules(engine)}
            elif args.operation=='cancel':
                result=schedule_cancel(engine,args.name,approved=args.apply)
            elif args.operation=='tick':
                result=schedule_tick(engine)
            else:
                import time
                print("Read-only scheduler active. Ctrl+C stops watching.",file=sys.stderr,flush=True)
                try:
                    while True:
                        try:
                            value=schedule_tick(engine)
                            if value["status"]!="idle":
                                print(json.dumps(value,ensure_ascii=False),flush=True)
                        except OperatorError as exc:
                            if "Workspace is busy" not in str(exc):
                                raise
                        time.sleep(args.interval)
                except KeyboardInterrupt:
                    return 0
        elif args.mode=='draft':
            from .draft import draft
            result=draft(args.request,args.local_port,args.model)
        elif args.mode=='plan':
            from .reasoning import plan_request
            result=plan_request(engine,args.request,args.local_port,args.model)
        elif args.mode=='memory':
            from .reasoning import remember, memories, forget
            if args.operation=='remember':
                result=remember(engine,args.request,args.recording,approved=args.apply)
            elif args.operation=='forget':
                result=forget(engine,args.request,approved=args.apply)
            else:
                result=memories(engine)
        elif args.mode=='recover':
            from .reasoning import recovery_preview
            result=recovery_preview(engine,args.run)
        elif args.mode=='diagnose':
            from .reasoning import diagnose
            result=diagnose(engine,args.run)
        elif args.mode=='runs':
            from .memory import recent_runs
            result={'status':'observed','runs':recent_runs(engine,args.limit)}
        elif args.mode=='audit':
            from .audit import audit_run
            result=audit_run(engine,args.run)
        elif args.mode=='run':
            plan,route,tokens=plan_command(args.command,args.local_port,args.model)
            if route=='local-model' and args.apply: raise OperatorError('Model-generated plans must be reviewed first. Copy the preview JSON plan into a separate run with --apply.')
            result=engine.execute(plan,approved=args.apply); result.update(route=route,model_tokens=tokens)
        elif args.mode=='desktop':
            from .desktop import execute_desktop
            result=execute_desktop(engine,args)
        elif args.mode=='task':
            from .tasks import execute_task
            result=execute_task(engine,args)
        elif args.mode=='voice':
            if args.speech_language=='as':
                from .assamese import assamese_preview
                result=assamese_preview(args.model_dir,args.wav,args.seconds,args.device)
            else:
                from .voice import voice_preview
                result=voice_preview(args.model_dir,args.wav,args.seconds,args.device,args.commands)
        elif args.mode=='rollback': result=engine.rollback(args.run,approved=args.apply)
        else:
            with engine.lock(): result={'status':'verified','receipts':engine.history()}
        print(json.dumps(result,ensure_ascii=False,indent=2)); return int(result['status'] in ('failed','uncertain','stopped','review_required'))
    except (OperatorError,OSError,ImportError,ValueError) as e:
        print(f'Error: {e}',file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
