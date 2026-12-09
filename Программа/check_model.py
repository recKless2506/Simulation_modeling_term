#!/usr/bin/env python3
"""Deterministic behavioral checks of the actual simulation engine."""
import csv,io,json,subprocess,tempfile
from pathlib import Path
from run_experiments import compile_model,ROOT
exe=compile_model()
base={'fixture':'normal','pr':0,'pa':0,'pf':0,'slo':.1,'shi':.1,'dlo':.05,'dhi':.05,'tau':.5,'M':4,'b':.2,'expo':0,'idem':1}
checks=[]
def run(**kw):
 cfg={**base,**kw};cmd=[str(exe)]
 for k,v in cfg.items():cmd += ['--'+k,str(v)]
 p=subprocess.run(cmd,capture_output=True,text=True,check=True)
 return {k:float(v) for k,v in next(csv.DictReader(io.StringIO(p.stdout))).items()}
def check(name,condition,detail):
 assert condition,name+': '+str(detail)
 checks.append({'name':name,'passed':True,'observed':detail})
x=run();check('One request without faults',x['Pconf']==1 and x['A']==1 and x['business_per_op']==1,x)
x=run(fixture='request_loss');check('First request lost',x['A']==2 and x['Pconf']==1 and x['business_per_op']==1,x)
x=run(fixture='response_loss',idem=0);check('Lost response produces duplicate without protection',x['Pdup']==1 and x['Nextra']==1,x)
x=run(fixture='response_loss');check('Lost response returns stored result',x['Pdup']==0 and x['A']==2 and x['cached_per_op']==1,x)
x=run(tau=.05,slo=.3,shi=.3,dlo=.01,dhi=.01,b=.01,M=20);check('Overlapping requests observe IN_PROGRESS',x['busy_per_op']>0 and x['Pdup']==0 and x['business_per_op']==1,x)
x=run(fixture='conflict');check('Different fingerprint is rejected',x['rejected']==.5 and x['business_per_op']==.5,x)
x=run(tau=.2);check('Response wins over simultaneous timeout',x['A']==1 and x['Pconf']==1,x)
x=run(fixture='response_loss',ttl=.05);check('Expired TTL permits another effect',x['Pdup']==1 and x['Nextra']==1,x)
x=run(fixture='response_loss',M=1);check('Attempt limit does not cancel committed effect',x['A']==1 and x['Punknown']==1 and x['Pzero']==0,x)
x=run(D=.1,slo=.3,shi=.3,dlo=.01,dhi=.01);check('Deadline does not cancel running work',x['Pconf']==0 and x['Punknown']==1 and x['business_per_op']==1,x)
x=run(pf=1);check('Failure before commit has no effect',x['Pzero']==1 and x['Pdup']==0 and x['A']==4,x)
x=run(dlo=.2,dhi=.2,D=.1);check('Expired queued request cannot start business work',x['Pzero']==1 and x['business_per_op']==0,x)
x=run(fixture='response_loss');y=run(fixture='response_loss');check('Exact reproducibility',x==y,{'equal':x==y})
# Counter streams must preserve arrivals across policy choices.
x=run(fixture='',T=10,idem=0,M=1);y=run(fixture='',T=10,idem=1,M=4)
check('Paired input cohort',x['N']==y['N'],{'Nsingle':x['N'],'Nretry':y['N']})
p=subprocess.run([str(exe),'--lambda','-1'],capture_output=True,text=True)
check('Invalid configuration rejected',p.returncode!=0,{'exit':p.returncode})
(ROOT/'Результаты'/'verification.json').write_text(json.dumps(checks,indent=2,ensure_ascii=False))
print(f'{len(checks)} checks passed')
