# kara_pr_auto.py — 노래방 수집기 v3.2.0 자동 PR 준비/생성 (루프 kara_loop.ps1 이 하루 수집이 끝난 뒤 부름)
# 2026-12-23 수집기 3호. 한영님 지시 "자동화를 최대화".
#  - config\routine.json 의 pr_mode 를 따름: off(안 함) / preview(미리보기만) / create(열린 노래방 PR 이 없을 때만 PR 생성).
#  - 병합(merge)·자동 병합(auto-merge)은 어떤 경우에도 하지 않음. auto_merge 설정은 항상 무시.
#  - gh CLI 가 없거나 로그인 안 됐으면 create 라도 preview 로 안전하게 내려가고 사유를 기록.
#  - 이미 게임 songs.js 에 들어간 곡은 kara_pr.py 가 건너뛰므로, 넣을 곡이 없으면 PR 을 만들지 않음.
#  - 결과는 state\pr_auto_status.json 에 기록(루프가 status.json 의 pr_* 항목으로 옮김).
# 옵션: --dry-run (pr_mode 와 상관없이 미리보기만), --force (오늘 이미 했어도 다시), --base 경로
import argparse, datetime, glob, json, os, re, shutil, subprocess, sys

APP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, APP)
import kara_common as C

REPO = 'jijuclub-tech/Jiju-01'
SONGS_REL = 'parking/games/karaoke/songs.js'
KST = datetime.timezone(datetime.timedelta(hours=9))
FIRST_UNREFLECTED_DAY = '20261220'   # 12/13~19 수집분은 PR #592 로 반영 끝. 그 뒤 배치부터 확인(이미 들어간 곡은 kara_pr 가 건너뜀)

def find_gh():
    for name in ('gh', 'gh.exe'):
        p = shutil.which(name)
        if p:
            return p
    for p in (r'C:\Program Files\GitHub CLI\gh.exe', r'C:\Program Files (x86)\GitHub CLI\gh.exe',
              os.path.expanduser(r'~\AppData\Local\Programs\GitHub CLI\gh.exe'), os.path.expanduser(r'~\scoop\shims\gh.exe')):
        if os.path.exists(p):
            return p
    return None

def gh_ready(gh):
    if not gh:
        return False, 'gh CLI 없음'
    try:
        p = subprocess.run([gh, 'auth', 'status', '-h', 'github.com'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        if p.returncode == 0:
            return True, 'gh 로그인됨'
        return False, 'gh 로그인 안 됨(종료코드 %d)' % p.returncode
    except Exception as e:
        return False, 'gh 확인 실패: ' + str(e)[:80]

def open_karaoke_prs(gh):
    """열린 PR 중 노래방 PR(브랜치 bot3/karaoke-* 또는 karaoke/*, 제목 '노래방:') 목록. 실패하면 None."""
    try:
        p = subprocess.run([gh, 'pr', 'list', '-R', REPO, '--state', 'open', '--limit', '100', '--json', 'number,title,headRefName,url'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
        if p.returncode != 0:
            return None
        rows = json.loads(p.stdout or '[]')
    except Exception:
        return None
    hits = []
    for r in rows:
        head = (r.get('headRefName') or '').lower()
        title = (r.get('title') or '').strip()
        if head.startswith('bot3/karaoke-') or head.startswith('karaoke/') or title.startswith('노래방:') or title.startswith('노래방 :'):
            hits.append(r)
    return hits

def batch_day(path):
    m = re.search(r'karaoke_songs_(\d{8})\.json$', os.path.basename(path))
    return m.group(1) if m else None

def candidate_batches(base):
    out = []
    for f in sorted(glob.glob(os.path.join(base, 'out', 'batches', 'karaoke_songs_*.json'))):
        d = batch_day(f)
        if d and d >= FIRST_UNREFLECTED_DAY:
            out.append(f)
    return out

def local_songs_repo(base, work):
    """gh 없이 미리보기할 때 쓰는 로컬 songs.js 사본(state\\dedupe\\songs_main.js)을 kara_pr --repo-dir 구조로 놓음."""
    src = os.path.join(base, 'state', 'dedupe', 'songs_main.js')
    if not os.path.exists(src):
        return None
    repo = os.path.join(work, 'local_repo')
    dst = os.path.join(repo, SONGS_REL)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    return repo

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default=None)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--batches', nargs='*', default=None, help='시험용: 배치 파일 직접 지정')
    a = ap.parse_args()
    base = a.base or os.environ.get('KARA_BASE') or os.path.dirname(APP)
    now = datetime.datetime.now(KST)
    today = now.strftime('%Y%m%d')
    state = os.path.join(base, 'state')
    os.makedirs(state, exist_ok=True)
    stf = os.path.join(state, 'pr_auto_status.json')
    cfg = C.load_routine(base)
    mode = cfg['pr_mode']
    res = {'program': 'karaoke_pr_auto', 'version': C.VERSION, 'checked_at': C.iso(now), 'day': today,
           'pr_mode': mode, 'auto_merge': False, 'effective_mode': None, 'result': None, 'reason': None,
           'batches': [], 'added': None, 'pr_url': None, 'open_karaoke_prs': None, 'notes': cfg.get('_notes') or []}
    prev = C.J(stf, {}) or {}

    def finish(result, reason=None, code=0):
        res['result'] = result
        if reason:
            res['reason'] = reason
        C.W(stf, res)
        print(json.dumps(res, ensure_ascii=False))
        sys.exit(code)

    if mode == 'off' and not a.dry_run:
        res['effective_mode'] = 'off'
        finish('꺼짐(pr_mode=off)')
    batches = a.batches if a.batches else candidate_batches(base)
    res['batches'] = [os.path.basename(b) for b in batches]
    if not batches:
        finish('미반영 배치 없음')
    # 같은 배치 묶음으로 오늘 이미 확인했으면 다시 하지 않음(네트워크·gh 호출 절약)
    if not a.force and prev.get('day') == today and prev.get('batches') == res['batches'] and prev.get('result') not in (None, '오류'):
        print(json.dumps({'skip': 'already checked today', 'prev': prev.get('result')}, ensure_ascii=False))
        sys.exit(0)

    gh = find_gh()
    ok_gh, gh_why = gh_ready(gh)
    res['gh'] = gh_why
    want_create = (mode == 'create') and not a.dry_run
    if want_create and not ok_gh:
        want_create = False
        res['notes'].append('pr_mode=create 이지만 %s → preview 로 내려감' % gh_why)
    if want_create:
        opens = open_karaoke_prs(gh)
        if opens is None:
            want_create = False
            res['notes'].append('열린 PR 목록을 확인하지 못해 preview 로 내려감')
        else:
            res['open_karaoke_prs'] = [{'number': o.get('number'), 'title': o.get('title'), 'head': o.get('headRefName'), 'url': o.get('url')} for o in opens]
            if opens:
                want_create = False
                res['notes'].append('열린 노래방 PR 이 있어 새로 만들지 않음(중복 방지) → preview 만')
                res['skipped_open_pr'] = True
    res['effective_mode'] = 'create' if want_create else 'preview'

    work = os.path.join(base, 'out', 'pr_auto', today + '_' + now.strftime('%H%M%S'))
    os.makedirs(work, exist_ok=True)
    cmd = [sys.executable, os.path.join(APP, 'kara_pr.py'), '--batches'] + batches + ['--work', os.path.join(work, 'work'), '--out', os.path.join(work, 'preview')]
    if want_create:
        cmd.append('--create-pr')
    elif not ok_gh:
        lr = local_songs_repo(base, work)
        if not lr:
            finish('오류', 'gh 없음 + 로컬 songs_main.js 없음', 2)
        cmd += ['--repo-dir', lr]
    try:
        p = subprocess.run(cmd, cwd=APP, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=1800)
    except Exception as e:
        finish('오류', 'kara_pr 실행 실패: ' + str(e)[:120], 2)
    res['exit'] = p.returncode
    plan = C.J(os.path.join(work, 'preview', 'plan.json'), None)
    if plan:
        res['added'] = len(plan.get('added') or [])
        res['skipped'] = len(plan.get('skipped') or [])
        res['before'] = plan.get('before'); res['after'] = plan.get('after')
        res['title'] = plan.get('title')
    res['preview_dir'] = os.path.join(work, 'preview')
    if p.returncode != 0:
        finish('오류', 'kara_pr 종료코드 %d: %s' % (p.returncode, (p.stderr or '')[-200:]), 2)
    if want_create:
        m = re.search(r'https://github\.com/\S+/pull/\d+', p.stdout or '')
        if m:
            res['pr_url'] = m.group(0)
        finish('PR 생성' if res['pr_url'] else ('넣을 곡 없음' if res.get('added') == 0 else 'PR 결과 확인 필요'))
    if res.get('skipped_open_pr'):
        finish('열린 노래방 PR 있음 · 미리보기만')
    finish('미리보기 완료 · 넣을 곡 %s' % res.get('added'))

if __name__ == '__main__':
    main()
