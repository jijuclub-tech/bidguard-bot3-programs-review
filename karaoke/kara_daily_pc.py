# kara_daily_pc.py — BIDGUARD 노래방 하루 곡 수집 (PC 백그라운드판) v3, 수집기 3호 노래수집기
# v3 2026-12-20: 기존 v1(2026-12-13) 규칙·출력 형식을 그대로 지키면서 다음을 고침.
#  - Invidious 장애 때 빠른 실패(시작 상태 확인) + 곡 사이 연속 실패 조기 중단, 종료코드 4 = 네트워크 장애(루프가 짧게 다시 시도)
#  - 후보의 금영 영상 번호가 이미 songs.js·이전 배치에 있으면 검색 없이 건너뜀(일본곡 헛검색 하루 10여 건 제거)
#  - 네트워크 실패·시간초과로 못 본 후보는 done.json 에 넣지 않음(다음 실행에서 다시 봄). 프로그램 오류도 done 에 넣지 않음
#  - songs.js 중복 기준에 '영상 번호'와 '괄호 앞 제목' 비교 추가, 중복 기준 파일 목록을 timing 에 기록
#  - AI 곡 2곡 목표를 못 채우면 부족(ai_short)으로 결과에 분명히 기록(20곡은 다른 장르로 채움)
#  - 감상용(반주 없음) 곡에 appr: true 기록
#  - 장르 비율·KY/TJ/감상용 수·대체영상 수를 결과에 요약
# 환경변수: N(기본 20), DAY(YYYYMMDD), TEST=1(시험: out\test 저장, state\done.json 안 건드림), MAXSEC, KARA_BASE
import json, os, re, sys, time, hashlib, datetime, glob, unicodedata
APP = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, APP)
import kara_common as C
from kara_common import J, W, nowk, iso
BASE = C.BASE
TEST = os.environ.get('TEST') == '1'
TODAY = os.environ.get('DAY') or nowk().strftime('%Y%m%d')
# v3.1 2026-12-23 (한영님 지시: 조회·수집 횟수 2배): 하루 목표 DAY_N(기본 40)곡을 두 회차로 나눠 받음.
#   1회차 03:00~ = 하루 파일의 절반(20곡)까지, 2회차 15:00~ = 하루 목표(40곡)까지. 같은 karaoke_songs_YYYYMMDD.json 에 이어 씀.
#   done_YYYYMMDD.flag 는 하루 목표를 채웠을 때만 씀. 회차 목표만 채우면 sess1_YYYYMMDD.flag.
#   장르 칸 목표는 하루 목표에 맞춰 2배(AI 는 하루 2곡 유지). N 을 직접 주면 그 값이 이번 실행 목표(예전 방식).
# v3.2.0: 기본값은 config\routine.json (없으면 40곡·15:00·20곡). 환경변수 DAY_N·SESSION2_HOUR 가 있으면 그것이 우선(시험용).
ROUTINE = C.load_routine(BASE)
_H1, _H2 = C.session_hours(ROUTINE)
DAY_TARGET = int(os.environ.get('DAY_N', str(ROUTINE['day_target'])))
SESSION_SPLIT_HOUR = int(os.environ.get('SESSION2_HOUR', str(_H2)))
SESSION1_HOUR = _H1
SESS1_TARGET = int(ROUTINE['session1_target']) if 'DAY_N' not in os.environ else max(1, DAY_TARGET // 2)
SESS1_TARGET = max(1, min(SESS1_TARGET, DAY_TARGET))
SESSION = 0
if 'N' in os.environ:
    NTARGET = int(os.environ['N'])
elif TEST:
    NTARGET = 20
else:
    SESSION = 1 if nowk().hour < SESSION_SPLIT_HOUR else 2
    NTARGET = SESS1_TARGET if SESSION == 1 else DAY_TARGET
DAYGOAL = NTARGET if TEST else DAY_TARGET
SCALE = max(1, DAYGOAL // 20)
MAXSEC = int(os.environ.get('MAXSEC', '3000'))
STATE = os.path.join(BASE, 'state'); DD = os.path.join(STATE, 'dedupe'); LOGS = os.path.join(BASE, 'logs'); POOLS = os.path.join(BASE, 'pools')
OUTDIR = os.path.join(BASE, 'out', 'test') if TEST else os.path.join(BASE, 'out', 'batches')
for d in (OUTDIR, LOGS, STATE):
    os.makedirs(d, exist_ok=True)
OUT = os.path.join(OUTDIR, 'karaoke_songs_%s%s.json' % (TODAY, '_test' if TEST else ''))
DONEF = os.path.join(OUTDIR, 'done_test.json') if TEST else os.path.join(STATE, 'done.json')
LOGF = os.path.join(LOGS, 'karaoke_%s%s.log' % (TODAY, '_test' if TEST else ''))
os.environ['KARA_LOG'] = LOGF
os.environ.setdefault('KARA_BASE', BASE)

def log(*a):
    C.append_log(LOGF, *a)

if not TEST and os.path.exists(OUT):
    _n = len(J(OUT, []) or [])
    if _n >= DAYGOAL:
        open(os.path.join(LOGS, 'done_%s.flag' % TODAY), 'w').write('already-complete %d' % _n)
        print('ALREADY complete', _n, OUT); sys.exit(0)
    if _n >= NTARGET:
        if SESSION == 1:
            open(os.path.join(LOGS, 'sess1_%s.flag' % TODAY), 'w').write('session1-complete %d' % _n)
        print('ALREADY session complete', _n, 'target', NTARGET, OUT); sys.exit(0)

import net, proc
from net import KYC, TJC, NetFail

LOCK = C.Lock(os.path.join(STATE, 'run_test.lock' if TEST else 'run.lock'))
if not LOCK.acquire():
    print('LOCKED: another instance is running'); sys.exit(3)
import atexit
atexit.register(LOCK.release)

TM = C.Timing(os.path.join(LOGS, 'timing_%s%s.json' % (TODAY, '_test' if TEST else '')), TODAY, TEST)
RUN = TM.run
T0 = TM.t0

# ---------- 중복 기준 ----------
N = proc.N
def N0(s):
    return N(re.sub(r'\(.*?\)|\[.*?\]', '', s or ''))

used = set(); keys = set(); tset = set(); t0set = set()
dedupe_sources = []
src = ''
for fn in ('songs_a.js', 'songs_b.js', 'songs_main.js'):  # songs_main.js: 최신 main 사본을 두면 자동으로 함께 씀(선택)
    p = os.path.join(DD, fn)
    if os.path.exists(p):
        src += open(p, encoding='utf-8').read() + '\n'
        dedupe_sources.append(fn)
for extra in [x for x in os.environ.get('KARA_SONGSJS', '').split(os.pathsep) if x.strip()]:
    if os.path.exists(extra):
        src += open(extra, encoding='utf-8').read() + '\n'
        dedupe_sources.append(extra)
pairs = set(re.findall(r'title: "([^"]+)", artist: "([^"]+)"', src))
used |= set(re.findall(r'(?:ky|kyv|tj|id): "([\w-]{11})"', src))
for a, b in pairs:
    keys.add(N(a) + '|' + N(b)); tset.add(N(a)); t0set.add(N0(a))
batch_files = sorted(glob.glob(os.path.join(BASE, 'out', 'batches', 'karaoke_songs_*.json')))
for extra_dir in [x for x in os.environ.get('KARA_EXTRA_BATCH_DIRS', '').split(os.pathsep) if x.strip()]:
    batch_files += sorted(glob.glob(os.path.join(extra_dir, 'karaoke_songs_*.json')))
nb = 0
for f in batch_files:
    if os.path.abspath(f) == os.path.abspath(OUT):
        continue
    nb += 1
    for r in J(f, []) or []:
        pl = r.get('payload', {})
        keys.add(N(pl.get('title', '')) + '|' + N(pl.get('artist', '')))
        tset.add(N(pl.get('title', ''))); t0set.add(N0(pl.get('title', '')))
        for k in ('ky', 'kyv', 'tj', 'video_id'):
            if pl.get(k):
                used.add(pl[k])
        for a in pl.get('alts', []) or []:
            if a.get('id'):
                used.add(a['id'])
dedupe_sources.append('batches:%d' % nb)
bad = set(J(os.path.join(DD, 'bad_ids.json'), []) or [])
try:
    bad |= set(re.findall(r"'([\w-]{11})'", open(os.path.join(DD, 'karaoke-alt-blocklist.js'), encoding='utf-8').read()))
except Exception:
    pass
bad |= {'qiKgAYJEQ58', 'yQuTLxt181w'}
ph = re.compile(r'(?:\+82[\s-]?1[016789]|01[016789])[\s-]?\d{3,4}[\s-]?\d{4}')
done = set(J(os.path.join(STATE, 'done.json'), []) or []) | (set(J(DONEF, []) or []) if TEST else set())
dedupe_sources.append('done.json:%d' % len(done))
recs = J(OUT, []) if os.path.exists(OUT) else []
have = {N(r['payload']['title']) + '|' + N(r['payload']['artist']) for r in recs}
for r in recs:
    pl = r['payload']
    for k in ('ky', 'kyv', 'tj', 'video_id'):
        if pl.get(k):
            used.add(pl[k])
    for a in pl.get('alts', []) or []:
        used.add(a['id'])
nowiso = iso()

def save():
    W(OUT, recs, indent=1)
    W(DONEF, sorted(done), indent=None)

def mkrec(payload, vid, evidence):
    h = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return dict(bot_id='map2-karaoke', dataset='karaoke_songs', batch_id='karaoke_songs_' + TODAY, source_id='youtube:' + vid,
                source_url='https://www.youtube.com/watch?v=' + vid, source_published_at=None, observed_at=nowiso, source_hash=h,
                payload=payload, evidence_refs=evidence)

def dupkey(e):
    return N(e['title']) + '|' + N(e['artist'])

def is_dup(e):
    k = dupkey(e)
    if k in keys or k in done or k in have:
        return True
    if e.get('mode') != 'kytj' and (N(e['title']) in tset or N0(e['title']) in t0set):
        return True
    # v3: 후보에 적힌 금영 영상 번호가 이미 쓰였으면 같은 곡이 다른 제목으로 이미 있는 것 → 검색 없이 건너뜀
    vers = [v.get('id') for v in (e.get('vers') or []) if v.get('id')]
    if vers and all(v in used for v in vers):
        return 'used-video'
    return False

def clean_alts(alts):
    out = []; seen = set()
    for a in alts or []:
        i = a.get('id')
        if not i or i in bad or i in seen or ph.search(a.get('title') or ''):
            continue
        seen.add(i); out.append(a)
    return out[:10]

# ---------- 검증: 금영 → 태진 (proc.proc) ----------
def do_kyTJ(e):
    p = dict(title=e['title'], artist=e['artist'], alias=e.get('alias') or [], akeys=e.get('akeys') or [N(e['artist'])], cat=e.get('cat'))
    for k in ('no', 'vers', 'src'):
        if e.get(k):
            p[k] = e[k]
    net.set_deadline(time.monotonic() + 260)
    try:
        r = proc.proc(p, used)
    finally:
        net.set_deadline(None)
    for kk in ('ky', 'kyv', 'tj'):
        if r.get(kk) and r[kk]['id'] in used and not (kk == 'kyv' and r.get('ky') and r['kyv']['id'] == r['ky']['id']):
            r.pop(kk)
    if r.get('kyv') and not r.get('ky'):
        r.pop('kyv')
    for kk in ('ky', 'kyv', 'tj'):
        if r.get(kk) and r[kk]['id'] in bad:
            r.pop(kk)
    if r.get('kyv') and not r.get('ky'):
        r.pop('kyv')
    if r.get('reject') or (not r.get('ky') and not r.get('tj')):
        return 'reject', 'no official KY/TJ'
    alts = [a for a in r.get('alts', []) if a['id'] not in used]
    alts = clean_alts(alts)
    for kk in ('ky', 'kyv', 'tj'):
        if r.get(kk):
            used.add(r[kk]['id'])
    for a in alts:
        used.add(a['id'])
    vid = (r.get('ky') or r.get('tj')); vsrc = 'KY' if r.get('ky') else 'TJ'
    payload = dict(title=p['title'], artist=p['artist'], category=e.get('cat'), country=e.get('country'), video_id=vid['id'], video_source=vsrc,
                   ky=(r.get('ky') or {}).get('id'), kyv=(r.get('kyv') or {}).get('id'), tj=(r.get('tj') or {}).get('id'), alts=alts, alias=p.get('alias') or [])
    if e.get('ballad'):
        payload['ballad'] = True
    recs.append(mkrec(payload, vid['id'], ['oembed:200', 'channel:official-' + vsrc])); have.add(dupkey(e))
    return 'ok:' + vsrc, ''

# ---------- 감상용(반주 없음): Invidious 검색 + oEmbed 200 ----------
BAD2 = ['노래방', 'karaoke', '가라오케', 'cover', '커버', 'reaction', '리액션', 'shorts', 'remix', '8d', 'spedup', 'slowed', 'mashup', 'tutorial', 'lesson', '레슨', 'nightcore', 'instrumental', '1hour', '1시간', '10hours', 'compilation', 'playlist', '플레이리스트', 'making', 'teaser', '티저', 'fulltrack', 'fullalbum']
def n2(s):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFC', s).lower())

def do_view(e):
    s = e['view']
    net.set_deadline(time.monotonic() + 300)
    try:
        cands = {}
        for q in s['queries']:
            for sort in ('relevance', 'view_count'):
                for v in proc.lst(net.search(q, sort)):
                    cands[v['videoId']] = v
        good = []
        for v in cands.values():
            t = v.get('title', ''); nt = n2(t); au = v.get('author', '')
            if v.get('authorId') in (KYC, TJC) or v['videoId'] in used or v['videoId'] in bad:
                continue
            if not any(n2(x) in nt for x in s['keys'] if n2(x)):
                continue
            if not any(n2(x) in n2(t + au) for x in s['akeys'] if n2(x)):
                continue
            if any(b in nt for b in BAD2) or v.get('liveNow') or v.get('isUpcoming'):
                continue
            if not (60 <= (v.get('lengthSeconds') or 0) <= s.get('maxlen', 720)) or not v.get('viewCount'):
                continue
            if ph.search(t):
                continue
            good.append(v)
        good.sort(key=lambda v: -v['viewCount'])
        ver = []
        for v in good:
            if len(ver) >= 11:
                break
            o = net.oe(v['videoId'])
            if o['code'] != 200:
                continue
            ver.append(dict(id=v['videoId'], title=o.get('title') or v['title'], author=o.get('author_name') or v.get('author', ''), views=v['viewCount']))
    finally:
        net.set_deadline(None)
    if not ver:
        return 'reject', 'no viewable video'
    ver.sort(key=lambda a: -(a.get('views') or 0))
    main = ver[0]; alts = clean_alts([a for a in ver[1:11] if a['id'] not in used])
    used.add(main['id'])
    for a in alts:
        used.add(a['id'])
    payload = dict(title=e['title'], artist=e['artist'], category=e['cat'], country=e.get('country'), video_id=main['id'], video_source='감상용',
                   ky=None, kyv=None, tj=None, alts=alts, alias=e.get('alias') or [], appr=True)
    recs.append(mkrec(payload, main['id'], ['oembed:200', 'video:감상용', 'author:' + main['author']])); have.add(dupkey(e))
    return 'ok:감상용', ''

fails = 0; stop = False; stop_reason = None; netfails = 0

def process(e, stage):
    global fails, stop, stop_reason, netfails
    t0 = time.monotonic(); st = iso(); res = '?'; why = ''
    try:
        if e['mode'] == 'view':
            res, why = do_view(e)
        else:
            res, why = do_kyTJ(e)
            if res == 'reject' and e['mode'] == 'auto':
                res, why = do_view(e)
        done.add(dupkey(e)); fails = 0
        if res.startswith('ok'):
            save(); log('OK', stage, e['title'], e['artist'], res, len(recs))
        else:
            save(); log('REJECT', stage, e['title'], why)
    except NetFail as x:
        fails += 1; netfails += 1; res = 'netfail'; why = str(x)[:100]
        log('NETFAIL', stage, e['title'], why)   # done 에 넣지 않음 → 다음 실행에서 다시 봄
        if fails >= 3 or not net.inv_available():
            stop = True; stop_reason = 'invidious-unavailable'
        if fails >= 5:
            stop = True; stop_reason = stop_reason or 'netfail-5'
    except Exception as x:
        res = 'error:' + repr(x)[:80]; why = repr(x)[:100]
        log('ERR', stage, e['title'], why)       # v3: 오류 후보는 done 에 넣지 않음
    sec = round(time.monotonic() - t0, 1)
    rec = dict(stage=stage, title=e['title'], artist=e['artist'], cat=e.get('cat'), country=e.get('country'), mode=e['mode'], result=res, start=st, end=iso(), seconds=sec)
    if why:
        rec['reason'] = why
    TM.song(**rec)
    return res.startswith('ok')

def cnt(pred):
    return sum(1 for r in recs if pred(r['payload'].get('category'), r['payload'].get('country')))

def load_pool(n):
    v = list(J(os.path.join(POOLS, 'pool_%s.json' % n), []) or [])
    for f in sorted(glob.glob(os.path.join(POOLS, 'extra_%s*.json' % n))):
        v += J(f, []) or []   # 봇이 나중에 채우는 추가 후보
    if n in ('foreign', 'kids'):
        v.sort(key=lambda e: -(e.get('views') or 0) if e.get('mode') == 'kytj' else 0)
    return v

POOL = {n: load_pool(n) for n in ('new', 'old', 'foreign', 'kids', 'classical', 'ai')}
OLD = ('trot', '7080', '90s', '2000s')
EXH = {}; SKIP = {'dup': 0, 'used_video': 0}

def run_target(stage, pool, pred, target, cap=None):
    if cap is None:
        cap = 14 * SCALE
    if stop:
        return
    s = TM.stage_begin(stage, pool=pool)
    have_n = cnt(pred); need = max(0, target - have_n); tried = 0; got = 0; skipped = 0
    for e in POOL[pool]:
        if got >= need or tried >= cap or stop or time.monotonic() - T0 > MAXSEC or len(recs) >= NTARGET:
            break
        if not pred(e.get('cat'), e.get('country')):
            continue
        d = is_dup(e)
        if d:
            skipped += 1
            SKIP['used_video' if d == 'used-video' else 'dup'] += 1
            if d == 'used-video':
                done.add(dupkey(e))
            continue
        tried += 1; got += process(e, stage)
    if need and got < need:
        EXH[stage] = need - got
    TM.stage_end(s, want=need, got=got, tried=tried, skipped_dup=skipped)

# ---------- 시작: Invidious 상태 확인 ----------
hs = TM.stage_begin('health-check')
HEALTH = net.health_check()
if not net.inv_available():
    stop = True; stop_reason = 'invidious-unavailable'
    log('STOP before collecting: invidious unavailable', json.dumps(HEALTH, ensure_ascii=False))
TM.stage_end(hs, health=HEALTH)

par = datetime.date(int(TODAY[:4]), int(TODAY[4:6]), int(TODAY[6:8])).toordinal() % 2
em = ('event', 'military') if par else ('military', 'event')
TARGETS = [
    ('new', 'new', lambda c, cc: c == 'new', 4 * SCALE),
    ('old', 'old', lambda c, cc: c in OLD, 4 * SCALE),
    ('foreign-JP', 'foreign', lambda c, cc: c == 'foreign' and cc == 'JP', 1 * SCALE),
    ('foreign-US', 'foreign', lambda c, cc: c == 'foreign' and cc == 'US', 1 * SCALE),
    ('foreign-CN', 'foreign', lambda c, cc: c == 'foreign' and cc == 'CN', 1 * SCALE),
    ('foreign-VN', 'foreign', lambda c, cc: c == 'foreign' and cc == 'VN', 1 * SCALE),
    ('ai', 'ai', lambda c, cc: c == 'ai', 2),
    ('kids', 'kids', lambda c, cc: c == 'kids', 2 * SCALE),
    ('gagok', 'classical', lambda c, cc: c == 'gagok', 1 * SCALE),
    ('classic', 'classical', lambda c, cc: c == 'classic', 1 * SCALE),
    ('ost', 'classical', lambda c, cc: c == 'ost', 1 * SCALE),
    ('event-military', 'classical', lambda c, cc: c == em[0], 1 * SCALE),
    ('event-military-2', 'classical', lambda c, cc: c == em[1], 1 * (SCALE - 1)),
]
log('=== run start v' + C.VERSION, TODAY, 'N', NTARGET, 'day_target', DAYGOAL, 'session', SESSION, 'have', len(recs), 'TEST' if TEST else '', 'dedupe', ','.join(dedupe_sources))
for name, pool, pred, tg in TARGETS:
    if tg <= 0:
        continue
    if len(recs) >= NTARGET:
        break
    run_target(name, pool, pred, tg)
# 칸을 못 채운 만큼 다른 장르로 보충 (하루 20곡 유지). AI 부족은 result.ai_short 로 기록
ai_have = cnt(lambda c, cc: c == 'ai')
if len(recs) < NTARGET and not stop:
    for name, pool, pred in (('fill-foreign', 'foreign', lambda c, cc: c == 'foreign'), ('fill-classical', 'classical', lambda c, cc: True),
                             ('fill-new', 'new', lambda c, cc: c == 'new'), ('fill-old', 'old', lambda c, cc: c in OLD), ('fill-kids', 'kids', lambda c, cc: c == 'kids')):
        if len(recs) >= NTARGET:
            break
        run_target(name, pool, pred, cnt(pred) + (NTARGET - len(recs)), cap=30 * SCALE)
save()

bycat = {}; bysrc = {}; nalts = 0
for r in recs:
    p = r['payload']
    c = p['category'] + (':' + p['country'] if p.get('country') else '')
    bycat[c] = bycat.get(c, 0) + 1
    bysrc[p.get('video_source')] = bysrc.get(p.get('video_source'), 0) + 1
    nalts += len(p.get('alts') or [])
classic_group = sum(1 for r in recs if r['payload'].get('category') in ('gagok', 'classic', 'ost', 'event', 'military'))
ai_short = max(0, 2 - ai_have)
result = dict(n=len(recs), target=NTARGET, day_target=DAYGOAL, session=SESSION, by_category=bycat, by_source=bysrc, alts=nalts, classic_group=classic_group,
              classic_group_pct=round(100.0 * classic_group / max(1, len(recs)), 1), ai=ai_have, ai_short=ai_short,
              exhausted_slots=EXH, skipped=SKIP, netfails=netfails, stop_reason=stop_reason, health=HEALTH,
              dedupe_sources=dedupe_sources, net=net.STATS, out=OUT, stopped_netfail=stop, version=C.VERSION)
TM.finish(result)
complete = len(recs) >= NTARGET
if not TEST and len(recs) >= DAYGOAL:
    open(os.path.join(LOGS, 'done_%s.flag' % TODAY), 'w').write(RUN['end'])
elif not TEST and SESSION == 1 and complete:
    open(os.path.join(LOGS, 'sess1_%s.flag' % TODAY), 'w').write(RUN['end'])
log('=== run end', len(recs), json.dumps(bycat, ensure_ascii=False), 'sec', RUN['seconds'], 'exhausted', EXH, 'ai_short', ai_short, 'stop', stop_reason)
print('RESULT', len(recs), OUT, json.dumps(bycat, ensure_ascii=False), 'seconds', RUN['seconds'], 'exhausted', json.dumps(EXH, ensure_ascii=False), 'ai_short', ai_short, 'stop', stop_reason)
if complete:
    sys.exit(0)
sys.exit(4 if stop_reason else 2)
