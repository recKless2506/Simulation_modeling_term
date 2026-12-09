#!/usr/bin/env python3
"""Statistics and figures. Requires matplotlib and scipy; core model does not."""
import csv,json,math,statistics,gzip
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import t as student
from run_experiments import ROOT
RDIR=ROOT/'Результаты';FIG=ROOT/'Графики';FIG.mkdir(exist_ok=True)
SC={'normal':'Штатная работа','loss':'Независимые потери','ack':'Потеря подтверждений','outage':'Недоступность','load':'Высокая нагрузка'}
PO={'single':'Одна попытка','fixed':'Фиксированные повторы','jitter':'Повторы с jitter','fixed_idem':'Фиксированные с ключом','jitter_idem':'Jitter с ключом'}
COL=['#777777','#d55e00','#e69f00','#0072b2','#009e73']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':160})
def interval(v):
 n=len(v);m=statistics.mean(v);sd=statistics.stdev(v) if n>1 else 0;h=float(student.ppf(.975,n-1))*sd/math.sqrt(n) if n>1 else 0
 return {'mean':m,'sd':sd,'half':h,'lo':m-h,'hi':m+h,'n':n}
def main():
 rows=list(csv.DictReader((RDIR/'runs.csv').open()));groups=defaultdict(list)
 meta={'scenario','policy','factor','value','run'}
 metrics=[k for k in rows[0] if k not in meta]
 for r in rows:groups[(r['scenario'],r['policy'],r['factor'],float(r['value']))].append(r)
 summary={};flat=[]
 for (s,p,f,v),rs in groups.items():
  key=f'{s}|{p}|{f}|{v:g}';summary[key]={m:interval([float(r[m]) for r in rs]) for m in metrics}
  for m,d in summary[key].items():flat.append(dict(scenario=s,policy=p,factor=f,value=v,metric=m,**d))
 with (RDIR/'summary.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=flat[0]);w.writeheader();w.writerows(flat)
 (RDIR/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
 def get(s,p,m,f='base',v=0):return summary[f'{s}|{p}|{f}|{v:g}'][m]
 pairs=[]
 for s in SC:
  for p0,p1 in [('single','fixed_idem'),('fixed','fixed_idem'),('jitter','jitter_idem'),('fixed_idem','jitter_idem')]:
   a={int(r['run']):r for r in groups[(s,p0,'base',0.0)]};b={int(r['run']):r for r in groups[(s,p1,'base',0.0)]}
   for m in ['Pconf','Pdup','A','latency_p95','Qmean_T','utilization_T']:
    pairs.append(dict(scenario=s,reference=p0,comparison=p1,metric=m,**interval([float(b[i][m])-float(a[i][m]) for i in sorted(a)])))
 with (RDIR/'paired.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=pairs[0]);w.writeheader();w.writerows(pairs)
 # Ideal low-load model, no queue or premature timeout. DP tracks active states by effect count.
 analytic=[]
 for s in ['normal','loss','ack']:
  pr,pa,pf={'normal':(0,0,0),'loss':(.05,.1,.02),'ack':(0,.3,0)}[s]
  for p in PO:
   idem=p.endswith('idem');M=1 if p=='single' else 4;active={0:1.};done=defaultdict(float);attempts=0
   for j in range(M):
    nxt=defaultdict(float)
    for k,prob in active.items():
     attempts+=prob
     if idem and k:
      nxt[k]+=prob*(pr+(1-pr)*pa);done[k]+=prob*(1-pr)*(1-pa)
     else:
      pn=pr+(1-pr)*pf;pe=(1-pr)*(1-pf)
      nxt[k]+=prob*pn;nxt[k+1]+=prob*pe*pa;done[k+1]+=prob*pe*(1-pa)
    active=nxt
   pc=sum(done.values());pd=sum(v for k,v in done.items() if k>1)+sum(v for k,v in active.items() if k>1)
   for m,expected in [('Pconf',pc),('Pdup',pd),('A',attempts)]:
    d=get(s,p,m);analytic.append(dict(scenario=s,policy=p,metric=m,analytic=expected,simulation=d['mean'],half=d['half'],error=d['mean']-expected))
 with (RDIR/'analytic.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=analytic[0]);w.writeheader();w.writerows(analytic)
 def save(fig,name):fig.tight_layout();fig.savefig(FIG/(name+'.png'),bbox_inches='tight');fig.savefig(FIG/(name+'.svg'),bbox_inches='tight');plt.close(fig)
 # Reliability and duplicates; numerical tables retain detailed CIs.
 fig,axs=plt.subplots(2,1,figsize=(9,7),sharex=True)
 x=np.arange(len(SC));width=.15
 for j,p in enumerate(PO):
  for ax,m in zip(axs,['Pconf','Pdup']):
   ax.bar(x+(j-2)*width,[100*get(s,p,m)['mean'] for s in SC],width,color=COL[j],label=PO[p]);ax.set_ylabel('Подтверждения, %' if m=='Pconf' else 'Операции с дубликатами, %');ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
 axs[0].legend(fontsize=8,ncol=2,loc='lower center',bbox_to_anchor=(.5,1.02),frameon=False);axs[1].set_xticks(x,list(SC.values()),rotation=12,ha='right');save(fig,'05_reliability')
 fig,axs=plt.subplots(1,2,figsize=(10,4))
 for j,p in enumerate(PO):
  axs[0].bar(x+(j-2)*width,[get(s,p,'A')['mean'] for s in SC],width,color=COL[j],label=PO[p])
  axs[1].bar(x+(j-2)*width,[100*get(s,p,'utilization_T')['mean'] for s in SC],width,color=COL[j])
 for ax in axs:ax.set_xticks(x,list(SC.values()),rotation=25,ha='right');ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
 axs[0].set_ylabel('Отправки на операцию');axs[1].set_ylabel('Загрузка работников, %');axs[0].legend(fontsize=7);save(fig,'06_cost')
 fig,axs=plt.subplots(1,3,figsize=(10,3.8))
 for j,p in enumerate(list(PO)[1:],1):
  for ax,m in zip(axs,['Pconf','Pdup','A']):
   vals=[get('loss',p,m,'M',v) if v!=4 else get('loss',p,m) for v in [1,2,4,6]];scale=100 if m!='A' else 1
   ax.errorbar([1,2,4,6],[scale*d['mean'] for d in vals],yerr=[scale*d['half'] for d in vals],marker='o',label=PO[p],color=COL[j],capsize=2)
 for ax,label in zip(axs,['Подтверждения, %','Дубликаты, %','Отправки на операцию']):ax.set(xlabel='Максимум попыток M',ylabel=label,xticks=[1,2,4,6]);ax.grid(alpha=.2)
 axs[2].legend(fontsize=6,loc='lower right');save(fig,'07_attempts')
 fig,axs=plt.subplots(1,2,figsize=(9,3.8))
 for j,p in enumerate(list(PO)[1:],1):
  vals=[get('loss',p,'latency_p95','b',v) if v!=.2 else get('loss',p,'latency_p95') for v in [.1,.2,.5]]
  axs[0].plot([.1,.2,.5],[d['mean'] for d in vals],'o-',label=PO[p],color=COL[j])
  vals=[get('loss',p,'Pconf','b',v) if v!=.2 else get('loss',p,'Pconf') for v in [.1,.2,.5]]
  axs[1].plot([.1,.2,.5],[100*d['mean'] for d in vals],'o-',color=COL[j])
 axs[0].set(ylabel='Средний по прогонам p95, с',xlabel='Начальная задержка b₀, с');axs[1].set(ylabel='Подтверждения, %',xlabel='Начальная задержка b₀, с');axs[0].legend(fontsize=7)
 for ax in axs:ax.grid(alpha=.2)
 save(fig,'08_backoff')
 fig,axs=plt.subplots(1,2,figsize=(9,3.7))
 for ax,s in zip(axs,['loss','ack']):
  for j,p in [(3,'fixed_idem'),(4,'jitter_idem')]:
   vals=[get(s,p,'Pdup','ttl',v) if v!=30 else get(s,p,'Pdup') for v in [.5,2,30]];ax.plot([.5,2,30],[100*d['mean'] for d in vals],'o-',color=COL[j],label=PO[p])
  ax.set(xscale='log',xlabel='TTL после фиксации, с',ylabel='Дубликаты, %',title=SC[s]);ax.set_xticks([.5,2,30],['0,5','2','30']);ax.grid(alpha=.2)
 axs[0].legend(fontsize=7);save(fig,'09_ttl')
 fig,axs=plt.subplots(1,2,figsize=(10,4))
 for ax,sl in zip(axs,[(0,3600),(0,60)]):
  for j,p in enumerate(PO):
   f=RDIR/'operations'/f'load__{p}__queue.csv';rs=list(csv.DictReader(f.open()));xx=[float(r['time']) for r in rs];yy=[float(r['queue']) for r in rs];ax.plot(xx,yy,label=PO[p],color=COL[j],linewidth=1)
  ax.set(xlim=sl,xlabel='Модельное время, с',ylabel='Запросы в очереди');ax.grid(alpha=.2)
 axs[0].legend(fontsize=7);save(fig,'10_queue')
 fig,axs=plt.subplots(1,2,figsize=(9,3.8));xx=np.arange(4)
 for j,p in [(3,'fixed_idem'),(4,'jitter_idem')]:
  for ax,m,scale in [(axs[0],'Pconf',100),(axs[1],'A',1)]:
   vals=[get('load',p,m)]+[get('load',p,m,'tuning',v) for v in [1,2,3]];ax.bar(xx+(j-3.5)*.32,[scale*d['mean'] for d in vals],.32,color=COL[j],label=PO[p])
 for ax in axs:ax.set_xticks(xx,['τ 0,8; c 4','τ 2; c 4','τ 0,8; c 6','τ 2; c 6'],rotation=15);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
 axs[0].set_ylabel('Подтверждения, %');axs[1].set_ylabel('Отправки на операцию');axs[0].legend(fontsize=7);save(fig,'11_tuning')
 fig,ax=plt.subplots(figsize=(8,4))
 for j,p in enumerate(PO):
  path=RDIR/'operations'/f'loss__{p}.csv'
  if path.exists():rs=csv.DictReader(path.open())
  else:rs=csv.DictReader(gzip.open(str(path)+'.gz','rt'))
  vals=sorted(float(r['latency']) for r in rs if r['status']=='1')
  ax.plot(vals,np.arange(1,len(vals)+1)/len(vals),color=COL[j],label=PO[p])
 ax.set(xlabel='Время до подтверждения, с',ylabel='Доля среди подтверждённых',xlim=(0,3.5),ylim=(0,1.01));ax.grid(alpha=.2);ax.legend(fontsize=8);save(fig,'12_latency')
 print(len(groups),'configurations analyzed')
if __name__=='__main__':main()
