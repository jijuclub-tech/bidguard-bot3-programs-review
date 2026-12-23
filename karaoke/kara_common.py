# kara_common.py — 노래방 수집기 v3 공통 도구 (경로·KST·JSON 입출력·잠금·기록)
# 2026-12-20 수집기 3호. 키·암호 없음. 파일은 지우지 않고, 쓰기는 임시파일 → 바꿔치기(원자적).
import json, os, sys, time, datetime, subprocess, tempfile

VERSION = '3.2.0'
KST = datetime.timezone(datetime.timedelta(hours=9))
APP = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get('KARA_BASE') or os.path.dirname(APP)

def nowk():
    return datetime.datetime.now(KST)

def iso(d=None):
    return (d or nowk()).isoformat(timespec='seconds')

def J(path, default=None):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except Exception:
        return default

def W(path, value, indent=1):
    """원자적 저장: 같은 폴더 임시 파일에 쓰고 os.replace."""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.tmp_', dir=d)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)  # 우리가 방금 만든 임시 파일만 정리
        raise

def append_log(path, *a):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'a', encoding='utf-8') as f:
        f.write(nowk().strftime('%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')

def pid_alive(pid):
    if not pid or pid <= 0:
        return False
    if os.name == 'nt':
        try:
            o = subprocess.run(['tasklist', '/FI', 'PID eq %d' % pid, '/NH'], capture_output=True, text=True, timeout=20).stdout
            return str(pid) in o
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True

class Lock:
    """잠금 파일(O_EXCL). 죽은 프로세스의 잠금만 치운다."""
    def __init__(self, path):
        self.path = path
        self.held = False
    def acquire(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                self.held = True
                return True
            except FileExistsError:
                try:
                    pid = int(open(self.path).read().strip() or 0)
                except Exception:
                    pid = 0
                if pid and pid_alive(pid):
                    return False
                try:
                    os.remove(self.path)
                except Exception:
                    return False
        return False
    def release(self):
        if self.held and os.path.exists(self.path):
            try:
                if int(open(self.path).read().strip() or 0) == os.getpid():
                    os.remove(self.path)
            except Exception:
                pass
        self.held = False

class Timing:
    """timing_YYYYMMDD.json: 실행(run)마다 단계·곡별 시작 시각(KST)과 걸린 초."""
    def __init__(self, path, day, test=False):
        self.path = path
        self.T = J(path, None) or {'date': day, 'timezone': 'Asia/Seoul (KST, UTC+9)', 'runs': []}
        self.run = {'run_id': nowk().strftime('%H%M%S'), 'test': test, 'program_version': VERSION,
                    'start': iso(), 'end': None, 'seconds': None, 'stages': [], 'songs': [], 'result': None}
        self.T['runs'].append(self.run)
        self.t0 = time.monotonic()
        self.save()
    def save(self):
        W(self.path, self.T)
    def stage_begin(self, name, **kw):
        s = dict(stage=name, start=iso(), seconds=None, _t=time.monotonic(), **kw)
        self.run['stages'].append(s)
        return s
    def stage_end(self, s, **kw):
        s['seconds'] = round(time.monotonic() - s.pop('_t', time.monotonic()), 1)
        s['end'] = iso()
        s.update(kw)
        self.save()
    def song(self, **kw):
        self.run['songs'].append(kw)
        self.save()
    def finish(self, result):
        self.run['end'] = iso()
        self.run['seconds'] = round(time.monotonic() - self.t0, 1)
        self.run['result'] = result
        self.save()


# ---- v3.2.0 (2026-12-23) 외부 설정 config\routine.json ----
# 관제기·사람이 코드 수정 없이 하루 목표·회차 시각·링크 점검 곡 수·PR 방식을 바꿀 수 있게 함.
# 파일이 없거나 깨졌으면 아래 기본값을 씀. auto_merge 는 어떤 값이 와도 항상 False (병합은 대표 승인 후에만, 코드 수준 금지).
ROUTINE_DEFAULTS = {
    'day_target': 40,
    'sessions': ['03:00', '15:00'],
    'session1_target': 20,
    'linkcheck_songs': 200,
    'pr_mode': 'create',
    'auto_backfill': True,
    'auto_merge': False,
}

def routine_path(base=None):
    return os.path.join(base or BASE, 'config', 'routine.json')

def load_routine(base=None):
    cfg = dict(ROUTINE_DEFAULTS)
    raw = J(routine_path(base), None)
    notes = []
    if isinstance(raw, dict):
        for k in ROUTINE_DEFAULTS:
            if k in raw:
                cfg[k] = raw[k]
    else:
        notes.append('routine.json 없음/읽기 실패 - 기본값 사용')
    def _int(k, lo, hi):
        try:
            v = int(cfg[k])
            if lo <= v <= hi:
                cfg[k] = v; return
        except Exception:
            pass
        notes.append('%s 값 잘못됨 - 기본값 %s' % (k, ROUTINE_DEFAULTS[k])); cfg[k] = ROUTINE_DEFAULTS[k]
    _int('day_target', 1, 400); _int('session1_target', 1, 400); _int('linkcheck_songs', 1, 2000)
    if cfg['session1_target'] > cfg['day_target']:
        cfg['session1_target'] = cfg['day_target']
    ss = cfg.get('sessions')
    ok = isinstance(ss, list) and len(ss) >= 1 and all(isinstance(x, str) and len(x) == 5 and x[2] == ':' and x[:2].isdigit() and x[3:].isdigit() for x in ss)
    if not ok:
        notes.append('sessions 값 잘못됨 - 기본값 사용'); cfg['sessions'] = list(ROUTINE_DEFAULTS['sessions'])
    if cfg.get('pr_mode') not in ('create', 'preview', 'off'):
        notes.append('pr_mode 값 잘못됨 - preview'); cfg['pr_mode'] = 'preview'
    cfg['auto_backfill'] = bool(cfg.get('auto_backfill', True))
    if raw and isinstance(raw, dict) and raw.get('auto_merge'):
        notes.append('auto_merge=true 요청은 무시함(병합 금지)')
    cfg['auto_merge'] = False
    cfg['_notes'] = notes
    return cfg

def session_hours(cfg):
    ss = cfg['sessions']
    h1 = int(ss[0][:2])
    h2 = int(ss[1][:2]) if len(ss) > 1 else 24
    return h1, h2
