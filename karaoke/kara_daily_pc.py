# kara_daily_pc.py — BIDGUARD 노래방 하루 곡 수집 (PC 백그라운드판, 수집기 3호 노래수집기)
# 2026-12-13 작성. 박스 원본(kara3000-state)은 건드리지 않은 PC 사본. 지출 0, YouTube Data API·AI 키 없음.
# 환경변수: N(기본 20), DAY(YYYYMMDD, 기본 오늘 KST), TEST=1(시험: out\test 에 저장, state\done.json 안 건드림)
import json,os,re,sys,time,hashlib,datetime,glob,unicodedata,subprocess
BASE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP=os.path.join(BASE,'app'); sys.path.insert(0,APP)
KST=datetime.timezone(datetime.timedelta(hours=9))
def nowk(): return datetime.datetime.now(KST)
TEST=os.environ.get('TEST')=='1'
TODAY=os.environ.get('DAY') or nowk().strftime('%Y%m%d')
NTARGET=int(os.environ.get('N','20'))
MAXSEC=int(os.environ.get('MAXSEC','3000'))
STATE=os.path.join(BASE,'state'); DD=os.path.join(STATE,'dedupe'); LOGS=os.path.join(BASE,'logs'); POOLS=os.path.join(BASE,'pools')
OUTDIR=os.path.join(BASE,'out','test') if TEST else os.path.join(BASE,'out','batches')
for d in (OUTDIR,LOGS): os.makedirs(d,exist_ok=True)
OUT=os.path.join(OUTDIR,'karaoke_songs_%s%s.json'%(TODAY,'_test' if TEST else ''))
DONEF=os.path.join(OUTDIR,'done_test.json') if TEST else os.path.join(STATE,'done.json')
if not TEST and os.path.exists(OUT):
    try:
        _n=len(json.load(open(OUT,encoding='utf-8')))
    except Exception: _n=0
    if _n>=NTARGET:
        open(os.path.join(LOGS,'done_%s.flag'%TODAY),'w').write('already-complete %d'%_n); print('ALREADY complete',_n,OUT); sys.exit(0)
os.environ['KARA_LOG']=os.path.join(LOGS,'karaoke_%s.log'%TODAY)
import net,proc
from net import log,KYC,TJC
def J(p,default=None):
    try:
        with open(p,encoding='utf-8') as f: return json.load(f)
    except Exception: return default
# ---------- 잠금: 한 번에 하나만 ----------
LOCK=os.path.join(STATE,'run_test.lock' if TEST else 'run.lock')
def pid_alive(pid):
    try:
        o=subprocess.run(['tasklist','/FI','PID eq %d'%pid,'/NH'],capture_output=True,text=True,timeout=20).stdout
        return str(pid) in o
    except Exception: return True
def take_lock():
    for _ in range(2):
        try:
            fd=os.open(LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd,str(os.getpid()).encode()); os.close(fd); return True
        except FileExistsError:
            try: pid=int(open(LOCK).read().strip() or 0)
            except Exception: pid=0
            if pid and pid_alive(pid): return False
            try: os.remove(LOCK)
            except Exception: return False
    return False
if not take_lock():
    print('LOCKED: another instance is running'); sys.exit(3)
import atexit
atexit.register(lambda: os.path.exists(LOCK) and os.remove(LOCK))
# ---------- 시간 기록 ----------
TJF=os.path.join(LOGS,'timing_%s%s.json'%(TODAY,'_test' if TEST else ''))
T=J(TJF,{'date':TODAY,'timezone':'Asia/Seoul (KST, UTC+9)','runs':[]})
RUN={'run_id':nowk().strftime('%H%M%S'),'test':TEST,'start':nowk().isoformat(timespec='seconds'),'end':None,'seconds':None,'stages':[],'songs':[],'result':None}
T['runs'].append(RUN); T0=time.monotonic()
def tsave():
    tmp=TJF+'.tmp'
    with open(tmp,'w',encoding='utf-8') as f: json.dump(T,f,ensure_ascii=False,indent=1)
    os.replace(tmp,TJF)
tsave()
# ---------- 중복 기준 ----------
N=proc.N
src=''
for fn in ('songs_a.js','songs_b.js'):
    p=os.path.join(DD,fn)
    if os.path.exists(p): src+=open(p,encoding='utf-8').read()+'\n'
used=set(re.findall(r'(?:ky|kyv|tj|id): "([\w-]{11})"',src))
keys={N(a)+'|'+N(b) for a,b in set(re.findall(r'title: "([^"]+)", artist: "([^"]+)"',src))}
tset={N(a) for a,b in set(re.findall(r'title: "([^"]+)", artist: "([^"]+)"',src))}
tset|={N(re.sub(r'\(.*?\)','',a)) for a,b in set(re.findall(r'title: "([^"]+)", artist: "([^"]+)"',src))}
for f in glob.glob(os.path.join(BASE,'out','batches','karaoke_songs_*.json')):
    if os.path.abspath(f)==os.path.abspath(OUT): continue
    for r in J(f,[]):
        pl=r.get('payload',{}); keys.add(N(pl.get('title',''))+'|'+N(pl.get('artist',''))); tset.add(N(pl.get('title','')))
        for k in ('ky','kyv','tj','video_id'):
            if pl.get(k): used.add(pl[k])
        for a in pl.get('alts',[]): used.add(a['id'])
bad=set(J(os.path.join(DD,'bad_ids.json'),[]))
try: bad|=set(re.findall(r"'([\w-]{11})'",open(os.path.join(DD,'karaoke-alt-blocklist.js'),encoding='utf-8').read()))
except Exception: pass
ph=re.compile(r'(?:\+82[\s-]?1[016789]|01[016789])[\s-]?\d{3,4}[\s-]?\d{4}')
done=set(J(os.path.join(STATE,'done.json'),[])) | set(J(DONEF,[]) if TEST else [])
recs=J(OUT,[]) if os.path.exists(OUT) else []
have={N(r['payload']['title'])+'|'+N(r['payload']['artist']) for r in recs}
for r in recs:
    pl=r['payload']
    for k in ('ky','kyv','tj','video_id'):
        if pl.get(k): used.add(pl[k])
    for a in pl.get('alts',[]): used.add(a['id'])
nowiso=nowk().isoformat(timespec='seconds')
def save():
    for p,v in ((OUT,recs),(DONEF,sorted(done))):
        tmp=p+'.tmp'
        with open(tmp,'w',encoding='utf-8') as f: json.dump(v,f,ensure_ascii=False,indent=1 if p==OUT else None)
        os.replace(tmp,p)
def mkrec(payload,vid,evidence):
    h=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return dict(bot_id='map2-karaoke',dataset='karaoke_songs',batch_id='karaoke_songs_'+TODAY,source_id='youtube:'+vid,source_url='https://www.youtube.com/watch?v='+vid,source_published_at=None,observed_at=nowiso,source_hash=h,payload=payload,evidence_refs=evidence)
def dupkey(e): return N(e['title'])+'|'+N(e['artist'])
def is_dup(e):
    k=dupkey(e)
    if k in keys or k in done or k in have: return True
    if e['mode']!='kytj' and (N(e['title']) in tset or N(re.sub(r'\(.*?\)','',e['title'])) in tset): return True
    return False
# ---------- 검증: 금영·태진 (proc.proc) ----------
def do_kyTJ(e):
    p=dict(title=e['title'],artist=e['artist'],alias=e.get('alias') or [],akeys=e.get('akeys') or [N(e['artist'])],cat=e.get('cat'))
    for k in ('no','vers','src'):
        if e.get(k): p[k]=e[k]
    net.set_deadline(time.monotonic()+260)
    try: r=proc.proc(p,used)
    finally: net.set_deadline(None)
    for kk in ('ky','kyv','tj'):
        if r.get(kk) and r[kk]['id'] in used and not(kk=='kyv' and r.get('ky') and r['kyv']['id']==r['ky']['id']): r.pop(kk)
    if r.get('kyv') and not r.get('ky'): r.pop('kyv')
    if r.get('reject') or (not r.get('ky') and not r.get('tj')): return 'reject'
    alts=[a for a in r.get('alts',[]) if a['id'] not in used and a['id'] not in bad and not ph.search(a.get('title') or '')]
    for kk in ('ky','kyv','tj'):
        if r.get(kk): used.add(r[kk]['id'])
    for a in alts: used.add(a['id'])
    vid=(r.get('ky') or r.get('tj')); vsrc='KY' if r.get('ky') else 'TJ'
    payload=dict(title=p['title'],artist=p['artist'],category=e.get('cat'),country=e.get('country'),video_id=vid['id'],video_source=vsrc,ky=(r.get('ky') or {}).get('id'),kyv=(r.get('kyv') or {}).get('id'),tj=(r.get('tj') or {}).get('id'),alts=alts,alias=p.get('alias') or [])
    recs.append(mkrec(payload,vid['id'],['oembed:200','channel:official-'+vsrc])); have.add(dupkey(e))
    return 'ok:'+vsrc
# ---------- 감상용(반주 없음): Invidious 검색 + oEmbed 200 ----------
BAD2=['노래방','karaoke','가라오케','cover','커버','reaction','리액션','shorts','remix','8d','spedup','slowed','mashup','tutorial','lesson','레슨','nightcore','instrumental','1hour','1시간','10hours','compilation','playlist','플레이리스트','making','teaser','티저','fulltrack','fullalbum']
def n2(s): return re.sub(r'[\W_]+','',unicodedata.normalize('NFC',s).lower())
def do_view(e):
    s=e['view']
    net.set_deadline(time.monotonic()+300)
    try:
        cands={}
        for q in s['queries']:
            for sort in ('relevance','view_count'):
                for v in proc.lst(net.search(q,sort)): cands[v['videoId']]=v
        good=[]
        for v in cands.values():
            t=v.get('title',''); nt=n2(t); au=v.get('author','')
            if v.get('authorId') in (KYC,TJC) or v['videoId'] in used or v['videoId'] in bad: continue
            if not any(n2(x) in nt for x in s['keys'] if n2(x)): continue
            if not any(n2(x) in n2(t+au) for x in s['akeys'] if n2(x)): continue
            if any(b in nt for b in BAD2) or v.get('liveNow') or v.get('isUpcoming'): continue
            if not (60<=(v.get('lengthSeconds') or 0)<=s.get('maxlen',720)) or not v.get('viewCount'): continue
            if ph.search(t): continue
            good.append(v)
        good.sort(key=lambda v:-v['viewCount'])
        ver=[]
        for v in good:
            if len(ver)>=11: break
            o=net.oe(v['videoId'])
            if o['code']!=200: continue
            ver.append(dict(id=v['videoId'],title=o.get('title') or v['title'],author=o.get('author_name') or v.get('author',''),views=v['viewCount']))
    finally: net.set_deadline(None)
    if not ver: return 'reject'
    main=ver[0]; alts=ver[1:11]
    used.add(main['id'])
    for a in alts: used.add(a['id'])
    payload=dict(title=e['title'],artist=e['artist'],category=e['cat'],country=e.get('country'),video_id=main['id'],video_source='감상용',ky=None,kyv=None,tj=None,alts=alts,alias=e.get('alias') or [])
    recs.append(mkrec(payload,main['id'],['oembed:200','video:감상용','author:'+main['author']])); have.add(dupkey(e))
    return 'ok:감상용'
fails=0; stop=False
def process(e,stage):
    global fails,stop
    t0=time.monotonic(); st=nowk().isoformat(timespec='seconds'); res='?'
    try:
        if e['mode']=='view': res=do_view(e)
        else:
            res=do_kyTJ(e)
            if res=='reject' and e['mode']=='auto': res=do_view(e)
        done.add(dupkey(e)); fails=0
        if res.startswith('ok'): save(); log('OK',stage,e['title'],e['artist'],res,len(recs))
        else: log('REJECT',stage,e['title'])
    except net.NetFail as x:
        fails+=1; res='netfail'; log('NETFAIL',stage,e['title'])
        if fails>=5: stop=True
    except Exception as x:
        res='error:'+repr(x)[:80]; log('ERR',stage,e['title'],repr(x)[:100]); done.add(dupkey(e))
    sec=round(time.monotonic()-t0,1)
    RUN['songs'].append(dict(stage=stage,title=e['title'],artist=e['artist'],cat=e.get('cat'),country=e.get('country'),mode=e['mode'],result=res,start=st,seconds=sec)); tsave()
    return res.startswith('ok')
def cnt(pred): return sum(1 for r in recs if pred(r['payload'].get('category'),r['payload'].get('country')))
def load_pool(n):
    v=J(os.path.join(POOLS,'pool_%s.json'%n),[])
    for f in sorted(glob.glob(os.path.join(POOLS,'extra_%s*.json'%n))): v+=J(f,[])  # 봇이 나중에 채우는 추가 후보
    if n in ('foreign','kids'): v.sort(key=lambda e:-(e.get('views') or 0) if e.get('mode')=='kytj' else 0)
    return v
POOL={n:load_pool(n) for n in ('new','old','foreign','kids','classical','ai')}
OLD=('trot','7080','90s','2000s')
EXH={}
def run_target(stage,pool,pred,target,cap=14):
    if stop: return
    s0=time.monotonic(); st=nowk().isoformat(timespec='seconds')
    have_n=cnt(pred); need=max(0,target-have_n); tried=0; got=0
    for e in POOL[pool]:
        if got>=need or tried>=cap or stop or time.monotonic()-T0>MAXSEC or len(recs)>=NTARGET: break
        if not pred(e.get('cat'),e.get('country')) or is_dup(e): continue
        tried+=1; got+=process(e,stage)
    if need and got<need: EXH[stage]=need-got
    RUN['stages'].append(dict(stage=stage,pool=pool,start=st,seconds=round(time.monotonic()-s0,1),want=need,got=got,tried=tried)); tsave()
par=datetime.date.today().toordinal()%2
em=('event','military') if par else ('military','event')
TARGETS=[
 ('new','new',lambda c,cc:c=='new',4),
 ('old','old',lambda c,cc:c in OLD,4),
 ('foreign-JP','foreign',lambda c,cc:c=='foreign' and cc=='JP',1),
 ('foreign-US','foreign',lambda c,cc:c=='foreign' and cc=='US',1),
 ('foreign-CN','foreign',lambda c,cc:c=='foreign' and cc=='CN',1),
 ('foreign-VN','foreign',lambda c,cc:c=='foreign' and cc=='VN',1),
 ('ai','ai',lambda c,cc:c=='ai',2),
 ('kids','kids',lambda c,cc:c=='kids',2),
 ('gagok','classical',lambda c,cc:c=='gagok',1),
 ('classic','classical',lambda c,cc:c=='classic',1),
 ('ost','classical',lambda c,cc:c=='ost',1),
 ('event-military','classical',lambda c,cc:c==em[0],1),
]
log('=== run start',TODAY,'N',NTARGET,'have',len(recs),'TEST' if TEST else '')
for name,pool,pred,tg in TARGETS:
    if len(recs)>=NTARGET: break
    run_target(name,pool,pred,tg)
# 칸을 못 채운 만큼 다른 장르로 보충 (기본 비율에 가깝게): 외국 기타 나라 → 가곡·클래식 → 신곡 → 옛노래 → 동요
if len(recs)<NTARGET and not stop:
    for name,pool,pred in (('fill-foreign','foreign',lambda c,cc:c=='foreign'),('fill-classical','classical',lambda c,cc:True),('fill-new','new',lambda c,cc:c=='new'),('fill-old','old',lambda c,cc:c in OLD),('fill-kids','kids',lambda c,cc:c=='kids')):
        if len(recs)>=NTARGET: break
        run_target(name,pool,pred,cnt(pred)+(NTARGET-len(recs)),cap=30)
save()
RUN['end']=nowk().isoformat(timespec='seconds'); RUN['seconds']=round(time.monotonic()-T0,1)
bycat={}
for r in recs: c=r['payload']['category']+(':'+r['payload']['country'] if r['payload'].get('country') else ''); bycat[c]=bycat.get(c,0)+1
RUN['result']=dict(n=len(recs),target=NTARGET,by_category=bycat,exhausted_slots=EXH,out=OUT,stopped_netfail=stop)
tsave()
if len(recs)>=NTARGET and not TEST:
    open(os.path.join(LOGS,'done_%s.flag'%TODAY),'w').write(RUN['end'])
log('=== run end',len(recs),json.dumps(bycat,ensure_ascii=False),'sec',RUN['seconds'],'exhausted',EXH)
print('RESULT',len(recs),OUT,json.dumps(bycat,ensure_ascii=False),'seconds',RUN['seconds'],'exhausted',json.dumps(EXH,ensure_ascii=False))
sys.exit(0 if len(recs)>=NTARGET else 2)
