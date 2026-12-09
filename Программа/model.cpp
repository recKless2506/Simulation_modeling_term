// Discrete event model. C++17, standard library only.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <deque>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <queue>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
struct Config {
 double T=3600,lambda=10,pr=.05,pa=.10,pf=.02,tau=.8,D=10,b=.2,bmax=2,ttl=30,slo=.04,shi=.12,dlo=.02,dhi=.20,delta=.005;
 int workers=4,M=4,run=0; bool idem=true,expo=true,outage=false; string fixture="";
};
uint64_t mix(uint64_t x){x+=0x9e3779b97f4a7c15ULL;x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL;x=(x^(x>>27))*0x94d049bb133111ebULL;return x^(x>>31);}
struct Op{double created=0,deadline=0,confirmed=-1;int attempts=0,effects=0,status=0;bool waiting=false;int key=0,fp=0;};
struct Key{int fp,owner,attempt;bool done;double expires;};
struct Ev{double t;int kind,id,j;long serial;string code;};
struct Later{bool operator()(const Ev&a,const Ev&b)const {if(a.t!=b.t)return a.t>b.t;if(a.kind!=b.kind)return a.kind>b.kind;return a.serial>b.serial;}};
struct Job{int id,j;double start;bool business;string code;};
struct Sim {
 Config c; vector<Op> ops; priority_queue<Ev,vector<Ev>,Later> cal;deque<pair<int,int>> q;unordered_map<int,Key> keys;
 unordered_map<long,Job> jobs; long serial=0,totalAttempts=0,business=0,cached=0,busyAnswers=0,late=0,expired=0;int busy=0,qmax=0;
 vector<array<double,3>> samples;double nextSample=0;
 double t=0,lastq=0,area=0,areaT=0,work=0,workT=0;vector<double> latency;ofstream trace;
 Sim(Config x,string tracefile=""):c(x){if(!tracefile.empty()){trace.open(tracefile);trace<<"time,event,operation,attempt,detail\n";}validate();}
 void validate(){if(c.lambda<=0||c.T<=0||c.workers<1||c.M<1||c.tau<=0||c.D<=0||c.ttl<=0||c.b<0||c.slo<0||c.shi<c.slo||c.dlo<0||c.dhi<c.dlo||min({c.pr,c.pa,c.pf})<0||max({c.pr,c.pa,c.pf})>1)throw runtime_error("Invalid configuration");}
 double u(int id,int j,int stream){uint64_t z=mix(20261209ULL+uint64_t(c.run)*0x100000001b3ULL);z=mix(z^uint64_t(id+1)*0x9e3779b97f4a7c15ULL);z=mix(z^uint64_t(j+1)*0xbf58476d1ce4e5b9ULL);z=mix(z^uint64_t(stream+1)*0x94d049bb133111ebULL);return ((z>>11)+.5)*(1.0/9007199254740992.0);}
 void log(string e,int id,int j,string d=""){if(trace.is_open())trace<<setprecision(12)<<t<<','<<e<<','<<id<<','<<j<<','<<d<<'\n';}
 void event(double at,int kind,int id,int j=0,string code=""){cal.push({at,kind,id,j,serial++,code});}
 bool down(double at){return c.outage&&at>=1200&&at<1230;}
 bool loss(int id,int j,int stream,double p){if(c.fixture=="request_loss"&&stream==1)return j==1;if(c.fixture=="response_loss"&&stream==3)return j==1;return u(id,j,stream)<p;}
 double delay(int id,int j,int stream){return c.dlo+(c.dhi-c.dlo)*u(id,j,stream);}
 void qtouch(){area+=q.size()*(t-lastq);areaT+=q.size()*max(0.0,min(t,c.T)-min(lastq,c.T));lastq=t;}
 void retry(int id,int j){auto&o=ops[id];if(o.status||o.attempts!=j||!o.waiting)return;o.waiting=false;
  if(j>=c.M){o.status=2;log("unknown",id,j);return;}
  double w=c.expo?u(id,j,6)*min(c.bmax,c.b*pow(2.0,j-1)):c.b;
  if(t+w<o.deadline)event(t+w,7,id,j+1); // otherwise deadline closes the operation
 }
 void send(int id,int j){auto&o=ops[id];if(o.status||j!=o.attempts+1||t>=o.deadline)return;
  o.attempts=j;o.waiting=true;++totalAttempts;log("send",id,j);event(min(t+c.tau,o.deadline),4,id,j);
  if(!loss(id,j,1,c.pr))event(t+delay(id,j,2),5,id,j);else log("request_lost",id,j);
 }
 void reply(int id,int j,string code){if(!loss(id,j,3,c.pa))event(t+delay(id,j,4),2,id,j,code);else log("response_lost",id,j,code);}
 void start(){while(busy<c.workers&&!q.empty()){
  qtouch();auto [id,j]=q.front();q.pop_front();auto&o=ops[id];
  if(t>=o.deadline){++expired;log("expired",id,j);continue;}
  bool biz=false;string code="";double dur=c.delta;
  if(down(t))code="TEMP";
  else if(!c.idem)biz=true;
  else {
   auto it=keys.find(o.key);if(it!=keys.end()&&it->second.done&&it->second.expires<=t){keys.erase(it);it=keys.end();log("ttl_expired",id,j);}
   if(it==keys.end()){keys[o.key]={o.fp,id,j,false,0};biz=true;}
   else if(it->second.fp!=o.fp)code="CONFLICT";
   else if(it->second.done){code="OK";++cached;}
   else{code="BUSY";++busyAnswers;}
  }
  if(biz){++business;dur=c.slo+(c.shi-c.slo)*u(id,j,5);if(c.outage&&t<1200&&t+dur>=1200){dur=1200-t;code="INTERRUPT";}}
  ++busy;work+=dur;workT+=max(0.0,min(t+dur,c.T)-min(t,c.T));
  long token=long(id)*100000+j;jobs[token]={id,j,t,biz,code};event(t+dur,1,id,j,code);log(biz?"business_start":"lookup_start",id,j,code);
 }}
 void init(){double at=0;int n=0;if(!c.fixture.empty()){
  Op o;o.created=0;o.deadline=c.D;o.key=0;o.fp=0;ops.push_back(o);event(0,6,0);
  if(c.fixture=="conflict"){o.created=.05;o.deadline=c.D+.05;o.fp=1;ops.push_back(o);event(.05,6,1);}return;
 }
 while(true){at+=-log1p(-u(n,0,0))/c.lambda;if(at>=c.T)break;Op o;o.created=at;o.deadline=at+c.D;o.key=n;o.fp=n;ops.push_back(o);event(at,6,n);++n;}}
 void run(){init();double previous=0;while(!cal.empty()){
  auto e=cal.top();cal.pop();auto&o=ops[e.id];
  if(e.kind==3&&o.status)continue;
  if(e.kind==4&&(o.status||!o.waiting||o.attempts!=e.j))continue;
  if(e.kind==7&&(o.status||o.attempts+1!=e.j))continue;
  while(nextSample<e.t){samples.push_back({nextSample,double(q.size()),double(busy)});nextSample+=1;}
  t=e.t;if(t<previous)throw runtime_error("Time reversed");previous=t;
  switch(e.kind){
   case 1:{long tok=long(e.id)*100000+e.j;auto job=jobs.at(tok);jobs.erase(tok);--busy;
    if(job.business){bool fail=job.code=="INTERRUPT"||down(t)||u(e.id,e.j,7)<c.pf;
     if(fail){if(c.idem){auto it=keys.find(o.key);if(it!=keys.end()&&it->second.owner==e.id&&it->second.attempt==e.j&&!it->second.done)keys.erase(it);}reply(e.id,e.j,"TEMP");log("business_failed",e.id,e.j);}
     else{++o.effects;if(c.idem)keys[o.key]={o.fp,e.id,e.j,true,t+c.ttl};log("commit",e.id,e.j);reply(e.id,e.j,"OK");}
    }else reply(e.id,e.j,job.code);
    start();break;
   }
   case 2:log("response",e.id,e.j,e.code);if(!o.status&&t<=o.deadline){if(e.code=="OK"){o.status=1;o.confirmed=t;latency.push_back(t-o.created);}else if(e.j==o.attempts&&o.waiting){if(e.code=="CONFLICT"){o.status=3;o.waiting=false;}else retry(e.id,e.j);}}else ++late;break;
   case 3:if(!o.status){o.status=2;o.waiting=false;log("deadline",e.id,e.j);}break;
   case 4:log("timeout",e.id,e.j);retry(e.id,e.j);break;
   case 5:qtouch();q.push_back({e.id,e.j});qmax=max(qmax,int(q.size()));log("enqueue",e.id,e.j);start();break;
   case 6:event(o.deadline,3,e.id);send(e.id,1);break;
   case 7:send(e.id,e.j);break;
  }
  if(busy<0||busy>c.workers)throw runtime_error("Invalid worker count");
 }
 qtouch();if(busy||!q.empty()||!jobs.empty())throw runtime_error("Not drained");
 for(auto&o:ops){if(o.attempts>c.M||!o.status)throw runtime_error("Invalid operation");if(c.idem&&c.ttl>=c.D&&c.fixture!="conflict"&&o.effects>1)throw runtime_error("Idempotency violated");}
 }
 vector<double> metrics(){double n=ops.size(),conf=0,dup=0,extra=0,zero=0,unc=0,unknown=0,rejected=0;
 for(auto&o:ops){conf+=o.status==1;dup+=o.effects>1;extra+=max(0,o.effects-1);zero+=o.effects==0;unc+=o.effects>=1&&o.status!=1;unknown+=o.status==2;rejected+=o.status==3;}
 double mean=0,p95=0;for(double a:latency)mean+=a;if(!latency.empty()){mean/=latency.size();sort(latency.begin(),latency.end());p95=latency[size_t(ceil(.95*latency.size()))-1];}
 return {n,conf/n,dup/n,extra,zero/n,unc/n,totalAttempts/n,mean,p95,business/n,cached/n,busyAnswers/n,area/max(t,1e-12),double(qmax),work/(c.workers*max(t,1e-12)),areaT/c.T,workT/(c.workers*c.T),unknown/n,rejected/n,double(expired),double(late),t};}
 void saveQueue(string file){ofstream f(file);f<<"time,queue,busy\n";for(auto a:samples)f<<a[0]<<','<<a[1]<<','<<a[2]<<'\n';}
 void saveOps(string file){ofstream f(file);f<<"operation,created,deadline,attempts,effects,status,confirmed,latency\n";for(int i=0;i<int(ops.size());++i){auto&o=ops[i];f<<setprecision(12)<<i<<','<<o.created<<','<<o.deadline<<','<<o.attempts<<','<<o.effects<<','<<o.status<<','<<o.confirmed<<','<<(o.confirmed>=0?o.confirmed-o.created:-1)<<'\n';}}
};
int main(int argc,char**argv){try{
 Config c;string out="",opsfile="",tr="",queuefile="";for(int i=1;i<argc;++i){string a=argv[i];if(i+1>=argc)throw runtime_error("Missing value");string v=argv[++i];
 if(a=="--T")c.T=stod(v);else if(a=="--lambda")c.lambda=stod(v);else if(a=="--pr")c.pr=stod(v);else if(a=="--pa")c.pa=stod(v);else if(a=="--pf")c.pf=stod(v);else if(a=="--M")c.M=stoi(v);else if(a=="--run")c.run=stoi(v);else if(a=="--idem")c.idem=stoi(v);else if(a=="--expo")c.expo=stoi(v);else if(a=="--outage")c.outage=stoi(v);else if(a=="--ttl")c.ttl=stod(v);else if(a=="--b")c.b=stod(v);else if(a=="--tau")c.tau=stod(v);else if(a=="--D")c.D=stod(v);else if(a=="--workers")c.workers=stoi(v);else if(a=="--slo")c.slo=stod(v);else if(a=="--shi")c.shi=stod(v);else if(a=="--dlo")c.dlo=stod(v);else if(a=="--dhi")c.dhi=stod(v);else if(a=="--fixture")c.fixture=v;else if(a=="--output")out=v;else if(a=="--operations")opsfile=v;else if(a=="--trace")tr=v;else if(a=="--queue")queuefile=v;else throw runtime_error("Unknown option "+a);}
 Sim s(c,tr);s.run();auto m=s.metrics();ostream* f=&cout;ofstream file;if(!out.empty()){file.open(out);f=&file;}
 *f<<"N,Pconf,Pdup,Nextra,Pzero,Punknown,A,latency_mean,latency_p95,business_per_op,cached_per_op,busy_per_op,Qmean,Qmax,utilization,Qmean_T,utilization_T,client_unknown,rejected,expired,late,Tobs\n";
 for(int i=0;i<int(m.size());++i)*f<<(i?",":"")<<setprecision(12)<<m[i];*f<<'\n';if(!opsfile.empty())s.saveOps(opsfile);if(!queuefile.empty())s.saveQueue(queuefile);
 }catch(const exception&e){cerr<<e.what()<<'\n';return 1;}return 0;}
