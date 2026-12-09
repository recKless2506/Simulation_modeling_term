#!/usr/bin/env python3
"""Compile and execute the full experiment plan; Python standard library only."""
import argparse, csv, io, json, os, shutil, subprocess, time, hashlib
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
HERE=Path(__file__).resolve().parent
SCENARIOS={
 'normal':{'lambda':10,'pr':0,'pa':0,'pf':0},
 'loss':{'lambda':10,'pr':.05,'pa':.10,'pf':.02},
 'ack':{'lambda':10,'pr':0,'pa':.30,'pf':0},
 'outage':{'lambda':10,'pr':.05,'pa':.10,'pf':.02,'outage':1},
 'load':{'lambda':45,'pr':.05,'pa':.10,'pf':.02}}
POLICIES={'single':{'M':1,'idem':0,'expo':0},'fixed':{'M':4,'idem':0,'expo':0},'jitter':{'M':4,'idem':0,'expo':1},'fixed_idem':{'M':4,'idem':1,'expo':0},'jitter_idem':{'M':4,'idem':1,'expo':1}}
def plan():
 p=[]
 for s in SCENARIOS:
  for v in POLICIES:p.append((s,v,'base',0,{}))
 for v in list(POLICIES)[1:]:
  for m in [1,2,6]:p.append(('loss',v,'M',m,{'M':m}))
  for b in [.1,.5]:p.append(('loss',v,'b',b,{'b':b}))
 for s in ['loss','ack']:
  for v in ['fixed_idem','jitter_idem']:
   for ttl in [.5,2]:p.append((s,v,'ttl',ttl,{'ttl':ttl}))
 for v in ['fixed_idem','jitter_idem']:
  p.append(('load',v,'tuning',1,{'tau':2}))
  p.append(('load',v,'tuning',2,{'workers':6}))
  p.append(('load',v,'tuning',3,{'workers':6,'tau':2}))
 return p

def compile_model():
 exe=HERE/('model.exe' if os.name=='nt' else 'model')
 compiler=shutil.which('clang++') or shutil.which('g++')
 if not compiler:raise SystemExit('Install a C++17 compiler: Xcode command line tools on macOS, g++ on Linux, MinGW on Windows.')
 subprocess.run([compiler,'-O3','-std=c++17',str(HERE/'model.cpp'),'-o',str(exe)],check=True)
 return exe

def execute(task):
 exe,results,s,v,factor,value,override,r,T=task
 ident=f'{s}__{v}__{factor}_{value}__{r:03d}'
 raw=Path(results)/'raw'/f'{ident}.csv'
 if raw.exists():
  return dict(next(csv.DictReader(raw.open())),scenario=s,policy=v,factor=factor,value=value,run=r)
 params={**SCENARIOS[s],**POLICIES[v],**override,'run':r,'T':T}
 cmd=[str(exe)]
 for k,x in params.items():cmd += ['--'+k,str(x)]
 if r==0 and factor=='base':cmd+=['--operations',str(Path(results)/'operations'/f'{s}__{v}.csv'),'--queue',str(Path(results)/'operations'/f'{s}__{v}__queue.csv')]
 cmd+=['--output',str(raw)]
 subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL)
 return dict(next(csv.DictReader(raw.open())),scenario=s,policy=v,factor=factor,value=value,run=r)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--reps',type=int,default=100);ap.add_argument('--jobs',type=int,default=4);ap.add_argument('--T',type=float,default=3600);ap.add_argument('--output',type=Path,default=ROOT/'Результаты');a=ap.parse_args()
 a.output.mkdir(parents=True,exist_ok=True)
 for sub in ['raw','operations']:(a.output/sub).mkdir(exist_ok=True)
 exe=compile_model();p=plan();t=time.time();rows=[]
 tasks=[(str(exe),str(a.output),s,v,f,x,o,r,a.T) for s,v,f,x,o in p for r in range(a.reps)]
 desired={'reps':a.reps,'T':a.T,'seed':20261209,'scenarios':SCENARIOS,'policies':POLICIES,'plan':p,'model_sha256':hashlib.sha256((HERE/'model.cpp').read_bytes()).hexdigest()}
 planfile=a.output/'plan.json'
 if planfile.exists() and json.loads(planfile.read_text())!=json.loads(json.dumps(desired)):
  raise SystemExit('Existing output uses another plan or model. Choose a new --output directory.')
 planfile.write_text(json.dumps(desired,ensure_ascii=False,indent=2))
 with ProcessPoolExecutor(max_workers=a.jobs) as pool:
  for i,future in enumerate(as_completed([pool.submit(execute,x) for x in tasks]),1):
   rows.append(future.result())
   if i%100==0:print(f'{i}/{len(tasks)} runs; {time.time()-t:.1f} s',flush=True)
 rows.sort(key=lambda r:(r['scenario'],r['policy'],r['factor'],float(r['value']),int(r['run'])))
 with (a.output/'runs.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
 (a.output/'execution.json').write_text(json.dumps({'runs':len(rows),'seconds':time.time()-t,'T':a.T,'R':a.reps},indent=2))
 print('Finished',len(rows),'runs',flush=True)
if __name__=='__main__':main()
