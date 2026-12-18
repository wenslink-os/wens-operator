import argparse, json, sys
from pathlib import Path
from .core import Engine, OperatorError
from .planner import plan_command

def main():
    p=argparse.ArgumentParser(description='WENS Operator: local, evidence-first actions')
    p.add_argument('--root',default=str(Path.home()/'.wens-operator'))
    sub=p.add_subparsers(dest='mode',required=True)
    run=sub.add_parser('run'); run.add_argument('command'); run.add_argument('--apply',action='store_true'); run.add_argument('--local-port',type=int); run.add_argument('--model',default='local')
    rb=sub.add_parser('rollback'); rb.add_argument('run'); rb.add_argument('--apply',action='store_true')
    sub.add_parser('history'); sub.add_parser('gui')
    args=p.parse_args()
    try:
        engine=Engine(args.root)
        if args.mode=='gui':
            from .gui import launch
            launch(engine); return 0
        if args.mode=='run':
            plan,route,tokens=plan_command(args.command,args.local_port,args.model)
            if route=='local-model' and args.apply: raise OperatorError('Model-generated plans must be reviewed first. Copy the preview JSON plan into a separate run with --apply.')
            result=engine.execute(plan,approved=args.apply); result.update(route=route,model_tokens=tokens)
        elif args.mode=='rollback': result=engine.rollback(args.run,approved=args.apply)
        else: result={'status':'verified','receipts':engine.history()}
        print(json.dumps(result,ensure_ascii=False,indent=2)); return int(result['status']=='failed')
    except (OperatorError,OSError,ImportError,ValueError) as e:
        print(f'Error: {e}',file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
