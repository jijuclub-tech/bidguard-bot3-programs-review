import json,time,urllib.request,urllib.parse,urllib.error,threading,random,os
INV='https://yt.chocolatemoo53.com'
KYC='UCDqaUIUSJP5EVMEI178Zfag'; TJC='UCZUhx8ClCv6paFW7qi3qljg'
UA={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124 Safari/537.36','Accept-Language':'ko-KR,ko;q=0.9'}
CONNECT_T=15      # socket timeout (connect + each recv)
TOTAL_T=25        # whole request (DNS+connect+read) hard limit, enforced from a side thread
class NetFail(Exception): pass
L=threading.Lock(); OE={}
_tl=threading.local()
def log(*a):
    with L:
        with open(os.environ.get('KARA_LOG','kara.log'),'a',encoding='utf-8') as f: f.write(time.strftime('%m-%d %H:%M:%S ')+' '.join(str(x) for x in a)+'\n')
def set_deadline(t): _tl.dl=t
def _check():
    dl=getattr(_tl,'dl',None)
    if dl and time.monotonic()>dl: raise NetFail('song deadline passed')
def fetch(url):
    """GET url with a hard overall limit. Runs in a daemon thread so even a hung DNS lookup or
    trickling socket can't block the caller longer than TOTAL_T+2 seconds."""
    _check()
    box={}
    def run():
        try:
            r=urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=CONNECT_T)
            t0=time.monotonic(); ch=[]
            while True:
                if time.monotonic()-t0>TOTAL_T: raise TimeoutError('read over %ss'%TOTAL_T)
                b=r.read(65536)
                if not b: break
                ch.append(b)
            r.close(); box['v']=b''.join(ch)
        except BaseException as e: box['e']=e
    th=threading.Thread(target=run,daemon=True); th.start(); th.join(TOTAL_T+2)
    if th.is_alive(): raise TimeoutError('hard timeout %ss'%TOTAL_T)
    if 'e' in box: raise box['e']
    return box['v']
def get(url,pause=1.2):
    for k in range(3):
        _check()
        try:
            v=json.loads(fetch(url).decode()); time.sleep(pause); return v
        except urllib.error.HTTPError as e:
            if e.code in (400,404): time.sleep(pause); return []
            log('http',e.code,url[:120]); time.sleep(min(90,10*(k+1)*(3 if e.code==429 else 1)))
        except NetFail: raise
        except Exception as e:
            log('neterr',str(e)[:80],url[:120]); time.sleep(5*(k+1)+random.random()*3)
    raise NetFail(url)
def chsearch(cid,q): return get(f'{INV}/api/v1/channels/{cid}/search?q='+urllib.parse.quote(q))
def search(q,sort='relevance'): return get(f'{INV}/api/v1/search?type=video&region=KR&sort={sort}&q='+urllib.parse.quote(q))
def oe(i):
    if i in OE: return OE[i]
    u='https://www.youtube.com/oembed?format=json&url='+urllib.parse.quote('https://www.youtube.com/watch?v='+i)
    v=None
    for k in range(3):
        _check()
        try:
            j=json.loads(fetch(u))
            v={'code':200,'author_url':j.get('author_url',''),'author_name':j.get('author_name',''),'title':j.get('title','')}; break
        except urllib.error.HTTPError as e:
            if e.code==429: log('oe429'); time.sleep(30*(k+1)); continue
            v={'code':e.code}; break
        except Exception as e:
            log('oeerr',str(e)[:60]); time.sleep(5*(k+1))
    if v is None: raise NetFail('oe '+i)
    time.sleep(0.4)
    with L: OE[i]=v
    return v
