import re
import net
from net import KYC,TJC
def N(s): return re.sub(r'[^0-9a-z가-힣]','',s.lower())
VORD={'':0,'[멜로디제거]':1,'[코러스]':2,'[고음질 MR]':3}
def lst(r): return [x for x in r if isinstance(x,dict) and x.get('type')=='video'] if isinstance(r,list) else []
def tnorm(s): return N(re.sub(r'\(.*?\)','',s))
def amatch(p,ar): return any(k and (k in ar or ar in k) for k in p['akeys']) if ar else False
def kyparse(v,p):
    t=v.get('title','')
    m=re.match(r'^(\[[^\]]*\])?\s*(.+?)\s+-\s+(.+?)\s*\(KY\.(\d+)\)',t)
    if not m: return None
    pre=m.group(1) or ''
    if pre in ('[KY ENTERTAINMENT]','[KY 금영노래방]'): pre=''
    if tnorm(m.group(2))!=N(p['title']) or not amatch(p,N(m.group(3))): return None
    return dict(id=v['videoId'],ver=pre,no=m.group(4),len=v.get('lengthSeconds') or 0,t=t,title=m.group(2))
def tjparse(v,p):
    t=v.get('title','')
    m=re.match(r'^\[TJ노래방([^\]]*)\]\s*(.+?)\s+-\s+(.+?)\s*/\s*TJ Karaoke',t)
    if not m: return None
    if tnorm(m.group(2))!=N(p['title']) or not amatch(p,N(m.group(3))): return None
    return dict(id=v['videoId'],ver=m.group(1).strip(' /'),len=v.get('lengthSeconds') or 0,t=t)
BAD=['노래방','karaoke','가라오케','mr','inst','반주','연속','모음','메들리','medley','1시간','1hour','반복','playlist','플레이리스트','cover','커버','teaser','티저','making','reaction','리액션','piano','피아노','guitar','기타','드럼','drum','연주','lesson','레슨','강좌','따라부르기','악보','부르는법','8d','spedup','slowed','remix','shorts','ai','교차편집','stagemix','1theklive',
 'dancepractice','안무','반응','외국인','처음들어본','mashup','멜로디','옥타브','파트','부르는','가사해석x','asmr','튜토리얼','tutorial','음역대','쉽게','easylyrics','eng/rom','colorcoded','체조','에어로빅','다이어트','댄스','춤','난이도','tourreport','behind','응원법','fanchant','dance','inpublic','mirrored','플래시몹','메이킹','part2','partii','노래교실','노래강사','배우기','하모니카','색소폰','saxophone','오카리나','ocarina','바이올린','violin','첼로','우쿨렐레','ukulele','harmonica','칼림바','kalimba','이어듣기','연속듣기','듣기좋은','모아듣기','꿀잼','몰아보기','full album','fullalbum','합본']
def ok(t,song):
    t2=t.replace(song,'')
    n=re.sub(r'[\s\W_]+','',t.lower())
    if any(b in n for b in BAD): return False
    if re.search(r'\s[+&＋]\s|\+', t2): return False
    return True
def proc(p,used):
    r={'p':p}
    # KY
    ky=[]
    for x in p.get('vers') or []:
        ky.append(dict(id=x['id'],ver=x['ver'],no=p.get('no'),len=x.get('len') or 0,t=x['t']))
    def kysearch():
        out=[]
        for q in (p['title'], p['title']+' '+p['artist']):
            out=[x for x in (kyparse(v,p) for v in lst(net.chsearch(KYC,q)) if v.get('authorId')==KYC) if x]
            if out: break
        return out
    if not ky: ky=kysearch()
    ky=[c for c in ky if c['id'] not in used]
    ky.sort(key=lambda c:VORD.get(c['ver'],9))
    if ky:
        r['ky']=ky[0]
        def trykyv(cands):
            for c in cands[:5]:
                o=net.oe(c['id'])
                if o['code']==200 and (o.get('author_url','').lower().endswith('/@karaokeky') or KYC in o.get('author_url','')): return c
        same=lambda L:[c for c in L if c['no']==ky[0]['no'] and c['ver'] in VORD and c['id'] not in used]
        kv=trykyv(same(ky))
        if not kv and p.get('vers'):
            more=[c for c in kysearch() if c['id'] not in {x['id'] for x in ky}]
            more.sort(key=lambda c:VORD.get(c['ver'],9))
            kv=trykyv(same(more))
        if kv: r['kyv']=kv
    # TJ
    tj=[]
    for q in (p['title'], p['title']+' '+p['artist']):
        tj=[x for x in (tjparse(v,p) for v in lst(net.chsearch(TJC,q)) if v.get('authorId')==TJC) if x and x['id'] not in used]
        if tj: break
    tjp=[c for c in tj if c['ver']==''] or [c for c in tj if not re.search('남자키|여자키|멜로디제거',c['ver'])]
    if tjp:
        o=net.oe(tjp[0]['id'])
        if o['code'] in (200,401): r['tj']=tjp[0]
    if not r.get('ky') and not r.get('tj'): r['reject']='no official'; return r
    # alts
    cands={}
    for s in ('relevance','view_count'):
        for v in lst(net.search(p['title']+' '+p['artist'],s)): cands[v['videoId']]=v
    good=[]
    for v in cands.values():
        t=v.get('title',''); au=v.get('author','')
        if v.get('authorId') in (KYC,TJC) or v['videoId'] in used: continue
        if N(p['title']) not in N(t): continue
        if not any(k and k in N(t+au) for k in p['akeys']): continue
        if not ok(t,p['title']) or v.get('liveNow') or v.get('isUpcoming'): continue
        if not (60<=(v.get('lengthSeconds') or 0)<=720) or not v.get('viewCount'): continue
        good.append(v)
    good.sort(key=lambda v:-v['viewCount'])
    alts=[]
    for v in good:
        if len(alts)>=10: break
        o=net.oe(v['videoId'])
        if o['code']!=200: continue
        alts.append(dict(id=v['videoId'],title=o.get('title') or v['title'],author=o.get('author_name') or v.get('author',''),views=v['viewCount']))
    r['alts']=alts
    if p.get('src')=='tj': respace(p,r)
    return r
def span(t,target):
    toks=t.split()
    for i in range(len(toks)):
        for j in range(i+1,min(len(toks),i+12)+1):
            c=' '.join(toks[i:j]); c=re.sub(r'^[\W_]+|[\W_]+$','',c) if not re.search(r'[!?]$',c) else re.sub(r'^[\W_]+','',c)
            if N(c)==target: return c
def respace(p,r):
    tg=N(p['title'])
    if r.get('ky') and r['ky'].get('title'):
        c=re.sub(r'\s*\([^()]*\)','',r['ky']['title']).strip()
        if N(c)==tg and len(c)<=30: p['title']=c; return
    if ' ' in p['title']: return
    from collections import Counter
    cnt=Counter(x for x in (span(a['title'],tg) for a in r.get('alts',[])) if x and len(x)<=30)
    if cnt: p['title']=cnt.most_common(1)[0][0]
