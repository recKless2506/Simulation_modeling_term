import java.util.*;

/** Discrete-event core for retry and idempotency coursework. Simulated time is driven by Main.clockEvent. */
public class RetryModel {
    final Main main;
    int scenario=1, policy=4, run=0;
    final double T;
    final double deadline=10, tau=0.8, serviceLo=0.04, serviceHi=0.12, delayLo=0.02, delayHi=0.20, delta=0.005, ttl=30, backoff=0.2, backoffMax=2;
    int workers=4, maxAttempts=4;
    final ArrayList<Op> ops=new ArrayList<>();
    final PriorityQueue<Ev> cal=new PriorityQueue<>();
    final ArrayDeque<Job> q=new ArrayDeque<>();
    final HashMap<Integer,Key> keys=new HashMap<>();
    final HashMap<Long,Job> jobs=new HashMap<>();
    long serial=0, attempts=0, business=0, cached=0, busyAnswers=0, expired=0, late=0;
    int busy=0,qmax=0, confirmed=0, duplicates=0, unknown=0;
    double t=0,origin=0,lastQ=0,area=0,work=0,latency=0;
    String status="Готово к запуску";
    static final class Op { double created, due=-1; int id, tries=0,effects=0,state=0; boolean waiting=false; Op(int n,double c){id=n;created=c;} }
    static final class Key { int fp,owner,attempt; boolean done; double expires; Key(int f,int o,int a,boolean d,double e){fp=f;owner=o;attempt=a;done=d;expires=e;} }
    static final class Ev implements Comparable<Ev> { double t; int kind,id,j; long seq; String code; Ev(double t,int k,int i,int j,long s,String c){this.t=t;kind=k;id=i;this.j=j;seq=s;code=c;} public int compareTo(Ev b){int x=Double.compare(t,b.t);if(x==0)x=Integer.compare(kind,b.kind);if(x==0)x=Long.compare(seq,b.seq);return x;} }
    static final class Job { int id,j; double start; boolean biz; String code; Job(int i,int a,double s,boolean b,String c){id=i;j=a;start=s;biz=b;code=c;} }
    public RetryModel(Main m){main=m;T=m.horizonSeconds;}
    long mix(long x){x+=0x9e3779b97f4a7c15L;x=(x^(x>>>30))*0xbf58476d1ce4e5b9L;x=(x^(x>>>27))*0x94d049bb133111ebL;return x^(x>>>31);}
    double u(int id,int j,int stream){long z=mix(20261209L+(long)run*0x100000001b3L);z=mix(z^((long)id+1)*0x9e3779b97f4a7c15L);z=mix(z^((long)j+1)*0xbf58476d1ce4e5b9L);z=mix(z^((long)stream+1)*0x94d049bb133111ebL);return ((z>>>11)+0.5)/9007199254740992.0;}
    void event(double at,int kind,int id,int j,String code){cal.add(new Ev(at,kind,id,j,serial++,code));}
    double lambda(){return scenario==4?45:10;}
    double pr(){return (scenario==1||scenario==3||scenario==4)?0.05:0;}
    double pa(){return scenario==2?0.30:((scenario==1||scenario==3||scenario==4)?0.10:0);}
    double pf(){return (scenario==1||scenario==3||scenario==4)?0.02:0;}
    boolean outage(){return scenario==3;}
    boolean idem(){return policy>=3;}
    boolean expo(){return policy==2||policy==4;}
    int max(){return policy==0?1:4;}
    void reset(){ops.clear();cal.clear();q.clear();keys.clear();jobs.clear();serial=attempts=business=cached=busyAnswers=expired=late=0;busy=qmax=confirmed=duplicates=unknown=0;origin=main.time();t=lastQ=origin;area=work=latency=0;status="Идёт прогон…";maxAttempts=max();
        double at=0;int id=0;while(true){at+=-Math.log1p(-u(id,0,0))/lambda();if(at>=T)break;Op o=new Op(id,origin+at);o.due=origin+at+deadline;ops.add(o);event(origin+at,6,id,0,"");id++;}main.armClock();}
    void touchQ(){area+=q.size()*(t-lastQ);lastQ=t;}
    boolean down(double at){double rel=at-origin;return outage()&&rel>=1200&&rel<1230;}
    void send(int id,int j){Op o=ops.get(id);if(o.state!=0||j!=o.tries+1||t>=o.due)return;o.tries=j;o.waiting=true;attempts++;event(Math.min(t+tau,o.due),4,id,j,"");if(u(id,j,1)>=pr())event(t+delay(id,j,2),5,id,j,"");}
    double delay(int id,int j,int s){return delayLo+(delayHi-delayLo)*u(id,j,s);}
    void retry(int id,int j){Op o=ops.get(id);if(o.state!=0||o.tries!=j||!o.waiting)return;o.waiting=false;if(j>=maxAttempts){o.state=2;unknown++;return;}double w=expo()?u(id,j,6)*Math.min(backoffMax,backoff*Math.pow(2,j-1)):backoff;if(t+w<o.due)event(t+w,7,id,j+1,"");}
    void reply(int id,int j,String code){if(u(id,j,3)>=pa())event(t+delay(id,j,4),2,id,j,code);}
    void start(){while(busy<workers&&!q.isEmpty()){touchQ();Job a=q.removeFirst();Op o=ops.get(a.id);if(t>=o.due){expired++;continue;}boolean biz=false;String code="";double dur=delta;
        if(down(t))code="TEMP";else if(!idem())biz=true;else{Key k=keys.get(o.id);if(k!=null&&k.done&&k.expires<=t){keys.remove(o.id);k=null;}if(k==null){keys.put(o.id,new Key(o.id,o.id,a.j,false,0));biz=true;}else if(k.done){code="OK";cached++;}else{code="BUSY";busyAnswers++;}}
        if(biz){business++;dur=serviceLo+(serviceHi-serviceLo)*u(a.id,a.j,5);if(outage()&&t<1200&&t+dur>=1200){dur=1200-t;code="INTERRUPT";}}
        busy++;work+=dur;long token=(long)a.id*100000+a.j;Job j=new Job(a.id,a.j,t,biz,code);jobs.put(token,j);event(t+dur,1,a.id,a.j,code);
    }}
    void step(){int processed=0;while(processed<256&&!cal.isEmpty()){Ev e=cal.poll();Op o=ops.get(e.id);if(e.kind==3&&o.state!=0||e.kind==4&&(o.state!=0||!o.waiting||o.tries!=e.j)||e.kind==7&&(o.state!=0||o.tries+1!=e.j))continue;t=e.t;
        switch(e.kind){case 1:{Job j=jobs.remove((long)e.id*100000+e.j);busy--;if(j.biz){boolean fail="INTERRUPT".equals(j.code)||down(t)||u(e.id,e.j,7)<pf();if(fail){if(idem()){Key k=keys.get(o.id);if(k!=null&&k.owner==e.id&&k.attempt==e.j&&!k.done)keys.remove(o.id);}reply(e.id,e.j,"TEMP");}else{o.effects++;if(idem())keys.put(o.id,new Key(o.id,e.id,e.j,true,t+ttl));reply(e.id,e.j,"OK");}}else reply(e.id,e.j,j.code);start();break;}
        case 2:if(o.state==0&&t<=o.due){if("OK".equals(e.code)){o.state=1;o.waiting=false;o.created=o.created;confirmed++;latency+=t-o.created;if(o.effects>1)duplicates++;}else if(e.j==o.tries&&o.waiting){if("CONFLICT".equals(e.code)){o.state=3;o.waiting=false;}else retry(e.id,e.j);}}else late++;break;
        case 3:if(o.state==0){o.state=2;o.waiting=false;unknown++;}break;
        case 4:retry(e.id,e.j);break;
        case 5:touchQ();q.addLast(new Job(e.id,e.j,t,false,""));qmax=Math.max(qmax,q.size());start();break;
        case 6:event(o.due,3,e.id,0,"");send(e.id,1);break;
        case 7:send(e.id,e.j);break;}
        processed++;}if(cal.isEmpty()){status="Прогон завершён · t="+String.format(java.util.Locale.US,"%.2f",t-origin)+" c";}main.armClock();}
    double nextEventTime(){return cal.isEmpty()?-1:cal.peek().t;}
    double pconf(){return ops.isEmpty()?0:(double)confirmed/ops.size();}
    double meanAttempts(){return ops.isEmpty()?0:(double)attempts/ops.size();}
    String summary(){double n=Math.max(1,ops.size());return String.format(java.util.Locale.US,"%s\nГоризонт поступления: %.0f с\nОпераций: %d    Подтверждено: %.3f    Повторов/операцию: %.3f\nБизнес-эффектов: %.3f/оп.    Кэш: %.3f/оп.    BUSY: %.3f/оп.\nСредняя очередь: %.3f    Максимум: %d    Загрузка: %.3f\nСредняя задержка подтверждения: %.3f c",status,T,ops.size(),pconf(),meanAttempts(),business/n,cached/n,busyAnswers/n,area/Math.max(1,t),qmax,work/(workers*Math.max(1,t)),confirmed==0?0:latency/confirmed);}
}
