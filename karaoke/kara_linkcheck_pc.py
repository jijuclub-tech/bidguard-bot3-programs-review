# kara_linkcheck_pc.py — 노래방 링크 유효성 릴레이 점검 (하루 100곡, 지출 0: oEmbed 만 사용, songs.js·저장소 수정 없음) v3
# v3 2026-12-20: ① songs.js 최신 사본(state/dedupe/songs_main.js)이 있으면 그것을 기준으로 점검
#   ② hard_fail_today 는 금영·태진 401(임베드 금지=정상)을 빼고 셈 ③ 실패 코드별 수(codes)와 제안마다 사유(reason) 기록
#   ④ 삭제 확정은 서로 다른 날짜 2일 이상 실패일 때만(같은 날 재실행은 1일로 셈) — 기존 규칙 유지, 링크·songs.js 삭제 없음
# 환경변수: LC_SONGS(기본 100), LC_PROPOSE_CAP(기본 10), TEST=1(시험: 상태·보고서를 test 용으로 분리), LC_SELFTEST=1(시험용 가짜 죽은 링크 1개 주입), DAY
import json,os,re,sys,time,datetime,glob,urllib.request,urllib.parse,urllib.error
# v3.2.0: KARA_BASE 를 따르면 시험용 사본(sandbox)에서도 같은 기준으로 동작
BASE=os.environ.get('KARA_BASE') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
KST=datetime.timezone(datetime.timedelta(hours=9))
def nowk(): return datetime.datetime.now(KST)
TEST=os.environ.get('TEST')=='1'; SELF=os.environ.get('LC_SELFTEST')=='1'
TODAY=os.environ.get('DAY') or nowk().strftime('%Y%m%d')
# v3.1 2026-12-23: 하루 100 -> 200곡
import kara_common as _C0
_RT=_C0.load_routine(BASE)
# v3.2.0: 기본값은 config\routine.json 의 linkcheck_songs (없으면 200). LC_SONGS 환경변수가 있으면 우선.
NSONGS=int(os.environ.get('LC_SONGS',str(_RT['linkcheck_songs']))); CAP=int(os.environ.get('LC_PROPOSE_CAP','10'))
MAXSEC=int(os.environ.get('LC_MAXSEC','4800'))  # v3.1: 200곡에 맞춰 시간 한도 2배(링크 간격 0.4초·429 중단·제안 상한 10 유지)
STATE=os.path.join(BASE,'state'); DD=os.path.join(STATE,'dedupe'); LOGS=os.path.join(BASE,'logs')
REPD=os.path.join(BASE,'out','test','linkcheck') if TEST else os.path.join(BASE,'out','linkcheck')
os.makedirs(REPD,exist_ok=True); os.makedirs(LOGS,exist_ok=True)
REP=os.path.join(REPD,'linkcheck_%s.json'%TODAY)
SF=os.path.join(STATE,'linkcheck_state_test.json' if TEST else 'linkcheck_state.json')
PF=os.path.join(STATE,'linkcheck_proposals_test.json' if TEST else 'linkcheck_proposals.json')
os.environ['KARA_LOG']=os.path.join(LOGS,'linkcheck_%s.log'%TODAY)
import net
from net import log
import kara_common as _C
def J(p,d=None):
    try:
        with open(p,encoding='utf-8') as f: return json.load(f)
    except Exception: return d
def W(p,v):
    tmp=p+'.tmp'
    with open(tmp,'w',encoding='utf-8') as f: json.dump(v,f,ensure_ascii=False,indent=1)
    os.replace(tmp,p)
# ----- 잠금 -----
LOCK=os.path.join(STATE,'linkcheck_test.lock' if TEST else 'linkcheck.lock')
import subprocess
def alive(pid):
    try: return str(pid) in subprocess.run(['tasklist','/FI','PID eq %d'%pid,'/NH'],capture_output=True,text=True,timeout=20).stdout
    except Exception: return True
def lock():
    for _ in range(2):
        try:
            fd=os.open(LOCK,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd,str(os.getpid()).encode()); os.close(fd); return True
        except FileExistsError:
            try: pid=int(open(LOCK).read().strip() or 0)
            except Exception: pid=0
            if pid and alive(pid): return False
            try: os.remove(LOCK)
            except Exception: return False
    return False
if not lock(): print('LOCKED'); sys.exit(3)
import atexit; atexit.register(lambda: os.path.exists(LOCK) and os.remove(LOCK))
T0=time.monotonic()
R={'date':TODAY,'timezone':'Asia/Seoul (KST, UTC+9)','test':TEST,'start':nowk().isoformat(timespec='seconds'),'end':None,'seconds':None,'stages':[],'per_song':[]}
def stage(name):
    s=dict(stage=name,start=nowk().isoformat(timespec='seconds'),end=None,seconds=None,_t=time.monotonic()); R['stages'].append(s); return s
def endst(s,**kw):
    s['end']=nowk().isoformat(timespec='seconds'); s['seconds']=round(time.monotonic()-s.pop('_t'),1); s.update(kw)
# ----- 곡 목록: songs.js(최신 사본) + 이전 배치 -----
def parse_songs_js(path):
    out=[]; s=open(path,encoding='utf-8').read()
    chunks=re.split(r'\n(?=  \{ title: ")',s)
    for ch in chunks[1:]:
        first=ch.split('\n',1)[0]
        m=re.match(r'  \{ title: "([^"]*)", artist: "([^"]*)"',first)
        if not m: continue
        head=first.split('//')[0]
        g=lambda k: (re.search(r'\b'+k+r': "([\w-]{11})"',head) or [None,None])[1]
        main=[(k,g(k)) for k in ('ky','kyv','tj') if g(k)]
        alts=re.findall(r'\{ id: "([\w-]{11})"',ch)
        if main or alts: out.append(dict(key='js:'+m.group(1)+'|'+m.group(2),src='songs.js',title=m.group(1),artist=m.group(2),main=main,alts=alts))
    return out
songs=[]
sp=os.path.join(DD,'songs_main.js')
if not os.path.exists(sp):
    sp=os.path.join(DD,'songs_b.js'); sp=sp if os.path.exists(sp) else os.path.join(DD,'songs_a.js')
SONGS_SRC=os.path.basename(sp)
songs+=parse_songs_js(sp)
for f in sorted(glob.glob(os.path.join(BASE,'out','batches','karaoke_songs_*.json'))):
    d=os.path.basename(f)[14:22]
    for r in J(f,[]):
        pl=r.get('payload',{})
        main=[(k,pl[k]) for k in ('ky','kyv','tj') if pl.get(k)]
        if not main and pl.get('video_id'): main=[('video',pl['video_id'])]
        songs.append(dict(key='batch'+d+':'+pl.get('title','')+'|'+pl.get('artist',''),src='batch '+d,title=pl.get('title',''),artist=pl.get('artist',''),main=main,alts=[a['id'] for a in pl.get('alts',[])]))
if SELF: songs.insert(0,dict(key='selftest:가짜 곡',src='selftest',title='시험용 가짜 곡',artist='시험',main=[('ky','AAAAAAAAAAA')],alts=[]))
ST=J(SF,{'cursor':0,'seq':0,'ids':{},'wraps':0})
if SELF and TEST and 'AAAAAAAAAAA' not in ST['ids']:
    ST['seq']+=1; ST['ids']['AAAAAAAAAAA']=dict(status='suspect',hard_days=['20261212'],temp_days=[],seq=ST['seq'],first='20261212',role='ky',last_code=404,song='selftest:가짜 곡')
IDS=ST['ids']
nsongs=len(songs)
log('linkcheck start',TODAY,'songs',nsongs,'cursor',ST['cursor'])
# ----- oEmbed 점검 -----
HARD=(400,401,403,404)
def oembed(i):
    u='https://www.youtube.com/oembed?format=json&url='+urllib.parse.quote('https://www.youtube.com/watch?v='+i)
    try:
        net.fetch(u); return 'ok',200
    except urllib.error.HTTPError as e:
        if e.code in HARD: return 'hard',e.code
        return 'temp',e.code
    except BaseException as e: return 'temp',type(e).__name__
state_cnt=dict(checked=0,ok=0,temp_fail=0,hard_fail=0,deleted_confirmed=0)
CODES={}
def note_code(role,kind,code):
    k='%s:%s'%(role or '?',code)
    CODES[k]=CODES.get(k,0)+1
    if kind=='ok':
        state_cnt['ok']+=1
    if kind=='hard' and not (role in ('tj','ky') and code==401):
        state_cnt['hard_fail']+=1
consec429=[0]; abort=[False]
def check_one(i,role,song_key,rec,first_try=True):
    kind,code=oembed(i)
    time.sleep(0.4)
    if code==429: consec429[0]+=1
    else: consec429[0]=0
    if consec429[0]>=5: abort[0]=True
    return kind,code
def apply(i,role,song_key,kind,code):
    e=IDS.get(i)
    if kind=='ok':
        if e and e.get('status')!='ok': e['recovered']=TODAY
        if e: e.update(status='ok',last_ok=TODAY,last_code=200,hard_days=[],temp_days=[]); 
        else: IDS[i]=dict(status='ok',last_ok=TODAY,last_code=200,hard_days=[],temp_days=[],role=role,song=song_key)
        return
    if e is None:
        ST['seq']+=1; e=IDS[i]=dict(status='suspect',hard_days=[],temp_days=[],seq=ST['seq'],first=TODAY,role=role,song=song_key)
    elif not e.get('seq') or e.get('status')=='ok':
        ST['seq']+=1; e.update(seq=ST['seq'],first=TODAY,hard_days=[],temp_days=[])
    e['last_code']=code; e['role']=role; e['song']=song_key; e['last_check']=TODAY
    if kind=='hard':
        # 금영 KY·태진 TJ 대표 영상은 oEmbed 401(임베드 금지; 게임은 kyv 또는 링크 아웃 사용)이 정상이라 삭제로 보지 않음. kyv·alts 의 401 은 재생 불가로 셈
        if role in ('tj','ky') and code==401: e.update(status='ok',last_ok=TODAY,note='ky/tj 401 = 임베드 금지(정상, kyv 또는 링크 아웃 사용)'); return
        if TODAY not in e['hard_days']: e['hard_days'].append(TODAY)
        e['status']='deleted_confirmed' if len(set(e['hard_days']))>=2 else 'suspect'
    else:
        if TODAY not in e['temp_days']: e['temp_days'].append(TODAY)
        if e.get('status')!='deleted_confirmed': e['status']='suspect' if e.get('hard_days') else 'temp'
# 1) 어제까지의 의심·일시 실패 재확인 (링크는 그대로)
s=stage('recheck-suspects')
rc=[i for i,e in IDS.items() if e.get('status') in ('suspect','temp','deleted_confirmed') and e.get('last_check')!=TODAY and (SELF or not i=='AAAAAAAAAAA' or TEST)]
rc.sort(key=lambda i:IDS[i].get('seq',0)); rc=rc[:300]
rc_done=0
for i in rc:
    if time.monotonic()-T0>MAXSEC or abort[0]: break
    e=IDS[i]; kind,code=check_one(i,e.get('role',''),e.get('song',''),e)
    state_cnt['checked']+=1; rc_done+=1
    state_cnt['ok' if kind=='ok' else 'temp_fail' if kind=='temp' else 'hard_fail']+=0
    note_code(e.get('role',''),kind,code)
    apply(i,e.get('role',''),e.get('song',''),kind,code)
endst(s,links=rc_done); W(SF,ST)
# 2) 오늘 구간: 커서부터 NSONGS곡의 대표(ky·kyv·tj)와 alts
s=stage('check-songs')
c0=ST['cursor']%max(1,nsongs); batch=[]; idx=c0; wrapped=False
for _ in range(min(NSONGS,nsongs)):
    batch.append(songs[idx]); idx+=1
    if idx>=nsongs: idx=0; wrapped=True
temp_retry=[]; seen_today=set(i for i,e in IDS.items() if e.get('last_check')==TODAY)
processed=0
for sg in batch:
    if time.monotonic()-T0>MAXSEC or abort[0]: break
    t1=time.monotonic(); n=0; st1=nowk().isoformat(timespec='seconds')
    for role,i in list(sg['main'])+[('alt',a) for a in sg['alts']]:
        if i in seen_today and IDS.get(i,{}).get('status')=='ok' and IDS[i].get('last_ok')==TODAY: continue
        kind,code=check_one(i,role,sg['key'],sg); n+=1; state_cnt['checked']+=1
        if kind=='temp': temp_retry.append((i,role,sg['key'])); 
        else:
            state_cnt['ok' if kind=='ok' else 'hard_fail']+=0; note_code(role,kind,code); apply(i,role,sg['key'],kind,code); IDS[i]['last_check']=TODAY
        seen_today.add(i)
        if abort[0]: break
    processed+=1
    R['per_song'].append(dict(key=sg['key'],src=sg['src'],links=n,start=st1,seconds=round(time.monotonic()-t1,1)))
ST['cursor']=(c0+processed)%max(1,nsongs)
if wrapped and processed>=1 and (c0+processed)>=nsongs: ST['wraps']=ST.get('wraps',0)+1
endst(s,songs=processed,cursor_before=c0,cursor_after=ST['cursor'],wrapped=wrapped and (c0+processed)>=nsongs,total_songs=nsongs); W(SF,ST)
# 3) 같은 실행 안에서 일시 실패 재시도 (60초 뒤 1회, 다시 60초 뒤 1회)
s=stage('retry-temp'); left=temp_retry; tried=0
for rnd in range(2):
    if not left or abort[0] or time.monotonic()-T0>MAXSEC: break
    time.sleep(60 if not TEST else 5); nxt=[]
    for i,role,sk in left:
        kind,code=check_one(i,role,sk,None); tried+=1
        if kind=='temp': nxt.append((i,role,sk)); IDS.setdefault(i,{})['last_code']=code
        else:
            state_cnt['ok' if kind=='ok' else 'hard_fail']+=0; note_code(role,kind,code); apply(i,role,sk,kind,code); IDS[i]['last_check']=TODAY
    left=nxt
for i,role,sk in left:
    state_cnt['temp_fail']+=1; apply(i,role,sk,'temp',IDS.get(i,{}).get('last_code','temp')); IDS[i]['last_check']=TODAY
endst(s,retried=tried,still_temp=len(left)); W(SF,ST)
# 4) 삭제·사용불가 확정 처리(하루 최대 CAP곡, 기록된 순서대로) + 제안 기록
s=stage('confirm-and-propose')
P=J(PF,{'songs':{}})
bykey={sg['key']:sg for sg in songs}
order=sorted([i for i,e in IDS.items() if e.get('status')=='deleted_confirmed'],key=lambda i:IDS[i].get('seq',0))
queue=[]
for i in order:
    k=IDS[i].get('song')
    if k and k not in queue: queue.append(k)
def okid(i): return IDS.get(i,{}).get('status')=='ok' and IDS[i].get('last_ok')
proposals=[]; handled=0
for k in queue:
    if handled>=CAP or time.monotonic()-T0>MAXSEC: break
    sg=bykey.get(k)
    if not sg: continue
    dead=[i for i in [x for _,x in sg['main']]+sg['alts'] if IDS.get(i,{}).get('status')=='deleted_confirmed']
    prev=P['songs'].get(k)
    if prev and sorted(prev.get('dead_ids',[]))==sorted(dead): continue   # 이미 같은 내용으로 제안함
    t1=time.monotonic(); actions=[]
    mains=dict((x,r) for r,x in sg['main'])
    alive_alts=[a for a in sg['alts'] if okid(a)]
    for i in dead:
        if i in mains:
            role=mains[i]
            alt_main=[x for r,x in sg['main'] if x not in dead and okid(x)]
            if alt_main: actions.append(dict(link=i,role=role,action='replace',with_id=alt_main[0],note='같은 곡의 다른 공식 반주 링크로 교체'))
            elif alive_alts: actions.append(dict(link=i,role=role,action='replace_with_alt_as_감상용',with_id=alive_alts[0],note='살아 있는 대체영상 중 첫째를 대표로(반주 없음 표시)'))
            else: actions.append(dict(link=i,role=role,action='remove_song_or_re-search',note='살아 있는 대체 링크 없음: 금영·태진 재검색 또는 곡 삭제 검토'))
        else: actions.append(dict(link=i,role='alt',action='remove_alt',note='대체영상 삭제'))
    pr=dict(song=k,title=sg['title'],artist=sg['artist'],src=sg['src'],dead_ids=dead,first_recorded_seq=min(IDS[i].get('seq',0) for i in dead),hard_days={i:IDS[i].get('hard_days') for i in dead},reason={i:{403:'비공개 또는 접근 제한(oEmbed 403)',404:'삭제·없음(oEmbed 404)',400:'잘못된 번호(oEmbed 400)',401:'임베드 금지(oEmbed 401)'}.get(IDS[i].get('last_code'),'코드 %s'%IDS[i].get('last_code')) for i in dead},actions=actions,confirmed_on=TODAY,seconds=round(time.monotonic()-t1,2))
    P['songs'][k]=pr; proposals.append(pr); handled+=1
W(PF,P)
endst(s,handled=handled,queue_len=len(queue),cap=CAP)
state_cnt['deleted_confirmed']=sum(1 for e in IDS.values() if e.get('status')=='deleted_confirmed')
R.update(checked=state_cnt['checked'],ok=state_cnt['ok'],temp_fail=state_cnt['temp_fail'],hard_fail_today=state_cnt['hard_fail'],deleted_confirmed=state_cnt['deleted_confirmed'],
   suspect_now=sum(1 for e in IDS.values() if e.get('status')=='suspect'),temp_now=sum(1 for e in IDS.values() if e.get('status')=='temp'),
   aborted_429=abort[0],proposals=proposals,songs_checked=processed,codes=CODES,songs_js_source=SONGS_SRC,version=_C.VERSION,
   note='checked=오늘 점검한 링크 수(재확인 포함). 링크는 첫 실패에서 지우지 않음. songs.js·저장소 미수정, 제안만 기록(다음 PR용).')
R['end']=nowk().isoformat(timespec='seconds'); R['seconds']=round(time.monotonic()-T0,1)
W(REP,R); W(SF,ST)
if not TEST and not abort[0] and processed>=min(NSONGS,nsongs): open(os.path.join(LOGS,'linkdone_%s.flag'%TODAY),'w').write(R['end'])
log('linkcheck end',json.dumps({k:R[k] for k in ('checked','ok','temp_fail','deleted_confirmed','songs_checked','seconds')}))
print('LINKCHECK',json.dumps({k:R[k] for k in ('checked','ok','temp_fail','hard_fail_today','deleted_confirmed','songs_checked','seconds')}),REP)
sys.exit(0)
