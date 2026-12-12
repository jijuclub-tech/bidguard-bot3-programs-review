# build_pools.py (box scratch) — makes the PC pool files. Reads box files read-only.
import json,re,glob,collections,sys
KS='/workspace/bidguard-shared/karaoke/kara3000-state/'
N=lambda s: re.sub(r'[^0-9a-z가-힣]','',s.lower())
src=open('/workspace/Jiju-01/parking/games/karaoke/songs.js').read()+'\n'+open('/workspace/Jiju-01-games-readonly/parking/games/karaoke/songs.js').read()
ents=re.findall(r'title: "([^"]+)", artist: "([^"]+)", cat: "(\w+)"',src)
keys={N(a)+'|'+N(b) for a,b,c in ents}; titles={N(a) for a,b,c in ents}
tnp={N(re.sub(r'\(.*?\)','',a)) for a,b,c in ents}
artcat=collections.defaultdict(collections.Counter)
for a,b,c in ents: artcat[N(b)][c]+=1
for f in glob.glob('/workspace/bidguard-shared/karaoke/batches/karaoke_songs_*.json'):
    for r in json.load(open(f)):
        pl=r['payload']; keys.add(N(pl['title'])+'|'+N(pl['artist'])); titles.add(N(pl['title']))
done=set(json.load(open(KS+'done.json')))
def used(t,a): 
    k=N(t)+'|'+N(a); return k in keys or k in done or N(t) in titles or N(re.sub(r'\(.*?\)','',t)) in tnp
picks=json.load(open(KS+'picks.json'))
OLD=('trot','7080','90s','2000s')
pool_new=[];pool_old=[];seen=set()
for p in picks:
    if used(p['title'],p['artist']) and (N(p['title'])+'|'+N(p['artist'])) in done|keys: continue
    k=N(p['title'])+'|'+N(p['artist'])
    if k in seen or p.get('src')=='kids' or p.get('artist') in ('의식곡','동요','군가'): continue
    seen.add(k)
    e=dict(p); e['mode']='kytj'
    (pool_new if p.get('cat')=='new' else pool_old if p.get('cat') in OLD else []).append(e)
# cands.json leftovers: category from artist majority in songs.js
extra_new=[];extra_old=[]
for c in sorted(json.load(open(KS+'cands.json')),key=lambda c:-(c.get('views') or 0)):
    k=N(c['title'])+'|'+N(c['artist'])
    if k in seen or k in done or k in keys or N(c['title']) in titles: continue
    cc=artcat.get(N(c['artist']))
    if not cc: continue
    cat=cc.most_common(1)[0][0]
    if cat not in ('new',)+OLD: continue
    seen.add(k)
    e=dict(title=c['title'],artist=c['artist'],alias=c.get('alias') or [],no=c.get('no'),vers=c.get('vers'),cat=cat,akeys=[N(c['artist'])],mode='kytj',views=c.get('views'))
    (extra_new if cat=='new' else extra_old).append(e)
pool_new+=extra_new; pool_old+=extra_old
# harvest-derived: JP foreign / kids / gagok / military
H=json.load(open(KS+'harvest_ky.json'))['vids']
KYV=('[KY ENTERTAINMENT]','[KY 금영노래방]')
def parse(t):
    m=re.match(r'^(\[[^\]]*\])?\s*(.+?)\s+-\s+(.+?)\s*\(KY\.(\d+)\)',t)
    if not m: return None
    pre=m.group(1) or ''
    if pre in KYV: pre=''
    return pre,m.group(2),m.group(3),m.group(4)
def clean_title(g):
    g=re.sub(r'\s*\([^()]*\)','',g); g=re.sub(r'\s*"[^"]*"|\s*\'[^\']*\'','',g); return g.strip()
byno=collections.OrderedDict()
for v in H:
    r=parse(v['t'])
    if not r: continue
    pre,g2,g3,no=r
    d=byno.setdefault(no,dict(g2=g2,g3=g3,vers=[],views=0,t=v['t']))
    d['vers'].append(dict(id=v['id'],ver=pre if pre in ('[멜로디제거]','[코러스]','[고음질 MR]') else '' if pre=='' else pre,t=v['t'],len=v.get('len') or 0))
    d['views']=max(d['views'],v.get('views') or 0)
KANA=re.compile(r'[\u3040-\u30ff]'); HANZI=re.compile(r'[\u4e00-\u9fff]')
pool_for=collections.defaultdict(list)
for no,d in byno.items():
    g2,g3=d['g2'],d['g3']; t=d['t']
    title=clean_title(g2)
    if not title or used(title,g3): continue
    vers=[x for x in d['vers'] if x['ver'] in ('','[멜로디제거]','[코러스]','[고음질 MR]')]
    if not vers: continue
    ak=[N(re.sub(r'\(.*','',g3))]
    pm=re.findall(r'\(([^()]*(?:\([^()]*\))?[^()]*)\)',g3)
    for x in pm:
        for y in re.split(r'\s+-\s+',x): 
            if N(y): ak.append(N(y))
    ak=[a for a in dict.fromkeys(ak) if a]
    base=dict(title=title,artist=g3.strip(),alias=[],no=no,vers=vers,akeys=ak,mode='kytj',views=d['views'])
    if re.search(r'가곡',g3) or re.search(r'군가',g3):
        base.update(cat='military' if '군가' in g3 else 'gagok',country=None); pool_for['classical'].append(base)
    elif re.search(r'동요|만화|주제가|주제곡',t) and not KANA.search(g3):
        base.update(cat='kids',country=None); pool_for['kids'].append(base)
    elif KANA.search(g3) or ('(' in g3 and HANZI.search(g3[g3.index('('):])):
        base.update(cat='foreign',country='JP'); pool_for['foreign'].append(base)
# TJ harvest: kids/gagok titles
for v in json.load(open(KS+'harvest_tj.json'))['vids']:
    m=re.match(r'^\[TJ노래방[^\]]*\]\s*(.+?)\s+-\s+(.+?)\s*/\s*TJ Karaoke',v['t'])
    if not m: continue
    title=clean_title(m.group(1)); art=m.group(2).strip()
    if not title or used(title,art): continue
    if art in ('동요',) or re.search(r'가곡',art):
        cat='kids' if art=='동요' else 'gagok'
        e=dict(title=title,artist=art,alias=[],akeys=[N(art)],mode='kytj',cat=cat,country=None,views=v.get('views') or 0)
        pool_for['kids' if cat=='kids' else 'classical'].append(e)
# hand gagok list (auto: kytj then view)
GAGOK="선구자 그리운 금강산 비목 보리밭 가고파 남촌 동심초 청산에 살리라 얼굴 목련화 사랑 마중 내 맘의 강물 별 기다리는 마음 님이 오시는지 강건너 봄이 오듯 오 나의 태양 봄처녀 아무도 모르라고 울밑에선 봉선화 못 잊어 진달래꽃 첫사랑 산촌 그네 그대 있음에 향수 연가 뱃노래 떠나가는 배 부처님 오신 날 이별의 노래 사공의 노래 소나무 얼굴 내가 만일 성불사의 밤 나는 이슬 바람이 불어오는 곳 고향 생각 동무 생각 하이 기다림 달무리 신아리랑 한 송이 흰 백합화 그리움 황혼의 노래".split(' ')
# naive split breaks multiword; use explicit list instead
GAGOK=["선구자","그리운 금강산","비목","보리밭","가고파","남촌","동심초","청산에 살리라","목련화","마중","내 맘의 강물","기다리는 마음","님이 오시는지","강건너 봄이 오듯","오 나의 태양","봄처녀","아무도 모르라고","울밑에선 봉선화","못 잊어","진달래꽃","산촌","그네","그대 있음에","연가","뱃노래","떠나가는 배","성불사의 밤","동무 생각","향수","고향 생각","사공의 노래","이별의 노래","별","내 마음","그리움","첫사랑","얼굴","사랑","오월의 노래","내 고향 남쪽 바다"]
for t in GAGOK:
    if used(t,'가곡') or N(t) in titles: continue
    pool_for['classical'].append(dict(title=t,artist='가곡',alias=[],akeys=['가곡'],mode='auto',cat='gagok',country=None,views=0,
       view=dict(queries=[t+' 가곡',t+' 가곡 성악'],keys=[t],akeys=['가곡','성악','소프라노','테너','바리톤','합창','조수미','신영옥','임웅균','김동규','박인수','엄정행'],maxlen=600)))
# hand lines
CNK={'甜蜜蜜':'첨밀밀','月亮代表我的心':'월량대표아적심','我只在乎你':'아지재호니','何日君再來':'하일군재래','小城故事':'소성고사','千言萬語':'천언만어','七里香':'칠리향','青花瓷':'청화자','稻香':'도향','夜曲':'야곡','安靜':'안정','雙截棍':'쌍절곤','等你下課':'등니하과','光年之外':'광년지외','泡沫':'포말','小幸運':'소행운','難忘今宵':'난망금소','老鼠愛大米':'노서애대미','月亮之上':'월량지상','最炫民族風':'최현민족풍','像我這樣的人':'상아저양적인','消愁':'소수','傳奇':'전기','人間':'인간','夢中人':'몽중인','愛很簡單':'애흔간단','後來':'후래','成全':'성전','十年':'십년','富士山下':'부사산하','好久不見':'호구불견','大城小愛':'대성소애','夜來香':'야래향','你的樣子':'니적양자'}
CNA={'鄧麗君':'등려군','周杰倫':'주걸륜','鄧紫棋':'등자기','田馥甄':'전복진','陳奕迅':'진혁신','王菲':'왕비','王力宏':'왕력굉','毛不易':'모불역','李健':'이건','陶喆':'도철','劉若英':'유약영','鳳凰傳奇':'봉황전기','李香蘭':'이향란','羅大佑':'나대우','李谷一':'이곡일','楊臣剛':'양신강'}
SKIP={'心願','月光','親愛的你','Counting Stars','Dust in the Wind','Aux Champs-Élysées','Hakuna Matata','Waiting For You','Tình Đầu Quá Chén','Em Là Nhất','Từ Hôm Nay','明天你好'}
FIX={'Havana':('하바나','카밀라 카베요','Camila Cabello'),'Monster':('몬스터','숀 멘데스','Shawn Mendes'),'Senorita':('세뇨리타','숀 멘데스','Shawn Mendes'),'Stitches':('스티치스','숀 멘데스','Shawn Mendes'),'Faded':('페이디드','앨런 워커','Alan Walker'),'Shape of My Heart':('셰이프 오브 마이 하트','스팅','Sting'),'Mambo No. 5':('맘보 No. 5','루 베가','Lou Bega'),"Livin' la Vida Loca":('리빙 라 비다 로카','리키 마틴','Ricky Martin'),'Waka Waka':('와카 와카','샤키라','Shakira'),'Hasta Siempre Comandante':('아스타 시엠프레','카를로스 푸에블라','Carlos Puebla'),'Alors on danse':('알로르 옹 당스','스트로마에','Stromae'),'Nel blu dipinto di blu Volare':('볼라레','도메니코 모두뇨','Domenico Modugno'),'Bella ciao':('벨라 차오','전통 민요','Bella Ciao'),'Bella Ciao':('벨라 차오','전통 민요','Bella Ciao')}
def hand(path):
    out=[]
    for ln in open(path,encoding='utf8'):
        ln=ln.strip()
        if not ln: continue
        f=ln.split('|'); f+=['']*(9-len(f))
        cat,cc,kt,ot,ka,oa,ml,xk,xa=f[:9]
        if ot in SKIP: continue
        if ot in FIX: kt,ka,oa=FIX[ot]
        cc=None if cc=='-' else cc
        if cc=='CN':
            ka_o=oa.split(' ')[0]; kt=CNK.get(ot,ot); ka=CNA.get(ka_o,ka_o); title=f'{kt}({ot})' if kt!=ot else ot; artist=f'{ka}({oa})' if ka!=ka_o else oa
        elif cc=='VN':
            title=ot; artist=oa if ka not in ('선 뚱 엠티피',) else f'{ka}({oa})'
        elif cat=='foreign' or cat=='ai':
            title=f'{kt}({ot})' if kt!=ot else ot; artist=f'{ka}({oa})' if ka!=oa else oa
        else:
            title=f'{kt}({ot})' if kt!=ot else ot; artist=f'{ka}({oa})' if ka!=oa else oa
        if oa in ('-',''): continue
        if used(title,artist) and N(ot) in titles: continue
        if N(kt) in titles and cat in ('classic','ost','event','military'): continue
        keys_=[ot]+[x for x in xk.split(';') if x]+([kt] if kt and kt!=ot and cat not in('foreign',) else [])
        aks=[oa]+[w for w in re.split(r'[\s,&.]+',oa) if len(w)>=4 and w.lower() not in ('the','and','with','feat')]+[x for x in xa.split(';') if x]
        if ka and cat!='foreign': aks.append(ka)
        e=dict(title=title,artist=artist,alias=[ot] if ot!=title else [],akeys=[N(a) for a in aks if N(a)],mode='view',cat=cat,country=cc,views=0,
             view=dict(queries=[f'{oa} {ot}',f'{ot} {oa} official'] if cat in('foreign','ai') else [f'{oa} {ot}',f'{kt} {ka}'],keys=keys_,akeys=[N(a) for a in aks if N(a)],maxlen=int(ml) if ml else 720))
        out.append(e)
    return out
for e in hand('/workspace/karaoke-pc-build/hand_foreign.txt')+hand('/workspace/karaoke-pc-build/hand_other.txt'):
    g='foreign' if e['cat']=='foreign' else 'ai' if e['cat']=='ai' else 'classical'
    pool_for[g].append(e)
# JP: most viewed first
for g in pool_for: 
    if g!='ai': pool_for[g].sort(key=lambda e:(e['mode']!='kytj',-(e.get('views') or 0)) if g=='kids' else 0)
pools=dict(new=pool_new,old=pool_old,foreign=pool_for['foreign'],kids=pool_for['kids'],classical=pool_for['classical'],ai=pool_for['ai'])
for k,v in pools.items():
    json.dump(v,open('/workspace/karaoke-pc-build/pool_%s.json'%k,'w'),ensure_ascii=False)
    c=collections.Counter((e.get('cat'),e.get('country'),e['mode']) for e in v)
    print(k,len(v),dict(c) if len(c)<20 else len(c))
