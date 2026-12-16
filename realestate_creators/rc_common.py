# -*- coding: utf-8 -*-
"""공통: 경로, KST 시각, 로그, 공손한 HTTP 요청(요청 사이 1~2초). 표준 라이브러리만 사용."""
import os, sys, json, time, random, datetime, urllib.request, urllib.error, urllib.parse

BASE = os.path.dirname(os.path.abspath(__file__))
KST = datetime.timezone(datetime.timedelta(hours=9))
IS_WIN = os.name == 'nt'

def now_kst():
    return datetime.datetime.now(KST)

def ts():
    return now_kst().strftime('%Y-%m-%d %H:%M:%S')

def load_config():
    p = os.path.join(BASE, 'config.json')
    cfg = {}
    if os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            cfg = json.load(f)
    d = {
        'invidious': 'https://yt.chocolatemoo53.com/api/v1',
        'db_path': os.path.join(BASE, 'data', 'creators.db'),
        'out_dir': r'C:\Users\<USER>\BIDGUARD_creators_out' if IS_WIN else os.path.join(BASE, 'out'),
        'first_run_per_creator': 3,      # 처음 들어오는 채널은 최신 N개
        'daily_per_creator': 5,          # 이후 하루에 채널당 최대 N개 신규
        'comments_per_item': 20,
        'sleep_min': 1.0, 'sleep_max': 2.0,
        'ai_enabled': True,
        'ai_max_per_day': 40,
        'ai_gap_min': 20, 'ai_gap_max': 40,
        'chrome_port': 9333,
        'chrome_profile': os.path.join(BASE, 'chrome_profile'),
        'chrome_path': '',
        'run_hour': 11,
    }
    d.update(cfg)
    return d

LOGF = None
def log(msg, level='INFO'):
    line = '%s [%s] %s' % (ts(), level, msg)
    try:
        print(line, flush=True)
    except Exception:
        print(line.encode('ascii', 'replace').decode(), flush=True)
    try:
        os.makedirs(os.path.join(BASE, 'logs'), exist_ok=True)
        with open(os.path.join(BASE, 'logs', 'rc_%s.log' % now_kst().strftime('%Y%m%d')), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass

_last = [0.0]
def polite_sleep(cfg):
    """모든 외부 요청 사이에 1~2초 쉰다."""
    gap = random.uniform(cfg['sleep_min'], cfg['sleep_max'])
    wait = _last[0] + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) BIDGUARD-creators-collector/1.0'

def http_get(url, cfg, tries=3, timeout=40, accept_lang='ko-KR,ko;q=0.9', backoff=3):
    """GET -> (status, bytes). 5xx/네트워크 오류는 점점 길게 쉬며 재시도(최대 tries). 로그인·차단 우회는 하지 않는다."""
    last = None
    for i in range(tries):
        polite_sleep(cfg)
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': accept_lang})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (403, 404, 410):
                return e.code, b''
            time.sleep(backoff * (i + 1))
        except Exception as e:
            last = e
            time.sleep(backoff * (i + 1))
    return (getattr(last, 'code', 0) or 0), b''

def http_json(url, cfg, tries=3, backoff=3):
    st, body = http_get(url, cfg, tries=tries, backoff=backoff)
    if st != 200 or not body:
        return None
    try:
        return json.loads(body.decode('utf-8', 'replace'))
    except Exception:
        return None
