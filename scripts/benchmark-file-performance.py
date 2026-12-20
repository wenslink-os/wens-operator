"""Compare two source trees on isolated file workflows; no GUI, network, or model calls."""
import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def worker(root, repetitions):
    sys.path.insert(0,str(root.resolve()))
    from operator_core.core import Engine, canonical, digest
    from operator_core.workflow import run_flow
    rows=[]
    for case,count,history_count in [('small',23,0),('history100',23,100),('listing1000',1000,0)]:
        for n in range(-1,repetitions):
            with tempfile.TemporaryDirectory(prefix='wens-perf-') as tmp:
                engine=Engine(tmp)
                (engine.files/'source.txt').write_bytes(b'alpha needle')
                for i in range(count-1): (engine.files/f'fixture{i:04}.txt').write_bytes(b'other text')
                # Synthetic valid pre-existing chain; fixture creation excluded from timing.
                if history_count:
                    prev='0'*64
                    with engine.audit.open('w',encoding='utf-8') as f:
                        for i in range(history_count):
                            row={'run':'fixture','time_ns':i,'action':'list_files','status':'verified','evidence':{'names':[]},'prev':prev}
                            row['hash']=digest(canonical(row)); prev=row['hash']; f.write(json.dumps(row,sort_keys=True)+'\n')
                commands=['list files'] if case=='listing1000' else ['list files','find files *.txt','search text needle','note new.txt: hello','copy file source.txt backup.txt']
                t0=time.perf_counter_ns(); cpu0=time.process_time_ns()
                results=[]
                for cmd in commands:
                    preview=run_flow(engine,cmd)
                    if preview['status']!='preview': raise RuntimeError('Preview failed')
                    result=run_flow(engine,cmd,approved=True)
                    results.append(result)
                cpu=(time.process_time_ns()-cpu0)/1e6; elapsed=(time.perf_counter_ns()-t0)/1e6
                valid=all(r['status']=='verified' and r['verification']['receipt_chain']=='valid' for r in results)
                names=results[0]['receipts'][0]['evidence']['names']
                expected=sorted(['source.txt']+[f'fixture{i:04}.txt' for i in range(count-1)])
                valid=valid and names==expected and len(engine.history())==history_count+len(commands)
                if case!='listing1000':
                    valid=valid and results[1]['receipts'][0]['evidence']['names']==expected and results[2]['receipts'][0]['evidence']['names']==['source.txt'] and (engine.files/'new.txt').read_bytes()==b'hello' and (engine.files/'backup.txt').read_bytes()==b'alpha needle'
                if not valid: raise RuntimeError(f'Outcome mismatch: {case}')
                if n>=0: rows.append({'case':case,'elapsed_ms':elapsed,'cpu_ms':cpu,'verified':True})
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path); p.add_argument('--candidate',type=Path); p.add_argument('--output',type=Path)
    p.add_argument('--repetitions',type=int,default=10); p.add_argument('--rounds',type=int,default=4); p.add_argument('--worker',type=Path,help=argparse.SUPPRESS)
    a=p.parse_args()
    if not 1<=a.repetitions<=100 or not 1<=a.rounds<=10: p.error('Repetition count out of range')
    if a.worker: print(json.dumps(worker(a.worker,a.repetitions))); return
    if not all((a.baseline,a.candidate,a.output)): p.error('Provide --baseline, --candidate and --output')
    roots={'baseline':a.baseline.resolve(),'candidate':a.candidate.resolve()}
    output={'platform':platform.platform(),'python':platform.python_version(),'scope':'Separate warm Python workers; synthetic files and receipt fixtures; actual preview and approved execution. Setup and independent validation outside time; no Windows claim from Linux.','rows':{k:[] for k in roots}}
    for i in range(a.rounds):
        for key in (list(roots) if i%2==0 else list(reversed(roots))):
            proc=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker',str(roots[key]),'--repetitions',str(a.repetitions)],check=True,capture_output=True,text=True,timeout=300)
            output['rows'][key].extend(json.loads(proc.stdout))
    output['summary']={}
    for case in ('small','history100','listing1000'):
        result={}
        for key,rows in output['rows'].items():
            selected=[r for r in rows if r['case']==case]
            result[key]={'trials':len(selected),'verified':sum(r['verified'] for r in selected),'median_ms':statistics.median(r['elapsed_ms'] for r in selected),'median_cpu_ms':statistics.median(r['cpu_ms'] for r in selected)}
        result['wall_reduction_pct']=100*(1-result['candidate']['median_ms']/result['baseline']['median_ms'])
        output['summary'][case]=result
    with a.output.open('x',encoding='utf-8') as f: json.dump(output,f,indent=2)
    print(json.dumps(output['summary'],indent=2))

if __name__=='__main__': main()
