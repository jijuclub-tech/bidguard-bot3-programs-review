# kara_pr.py — 노래방 배치(karaoke_songs_YYYYMMDD.json)를 게임 저장소 jijuclub-tech/Jiju-01 의 songs.js 에 넣어
# PR 을 '생성까지만' 하는 모듈. v3 2026-12-20 수집기 3호.
# v3.2.0 2026-12-23: --create-pr 전에 열린 노래방 PR 이 있는지 확인하고, 있으면(또는 확인 못 하면) 만들지 않음.
#  - 기본은 미리보기(dry-run): 임시 폴더에만 결과를 만들고 저장소·GitHub 는 건드리지 않음.
#  - --create-pr 일 때만: 새 브랜치 push + gh pr create. 병합(merge)·자동 병합(auto-merge)은 절대 하지 않음(병합은 한영님 승인 후).
#  - 인증은 gh CLI 로그인 상태를 그대로 씀. 토큰·키를 코드나 파일에 두지 않고 출력하지도 않음.
#  - PR #567 형식: 곡은 해당 분류 구역 끝에 넣고 구역 머리글 곡수를 고침, 감상용은 ky·kyv 에 감상 영상 + appr: true,
#    외국곡·동요 → cat "new", 가곡 → cat "classic" + alias "가곡", AI → cat "ai".
import argparse, json, os, re, shutil, subprocess, sys, tempfile, datetime, glob

APP = os.path.dirname(os.path.abspath(__file__))
KST = datetime.timezone(datetime.timedelta(hours=9))
REPO = 'jijuclub-tech/Jiju-01'
SONGS = 'parking/games/karaoke/songs.js'
BLOCK = {'qiKgAYJEQ58', 'yQuTLxt181w'}
SECTIONS = [  # (머리글 정규식, 이 구역에 들어가는 게임 cat)
    ('7080', r'^  // ---- 7080 '),
    ('90s', r'^  // ---- 90년대 '),
    ('2000s', r'^  // ---- 2000년대 '),
    ('new', r'^  // ---- 요즘 노래 '),
    ('trot', r'^  // ---- 트로트 '),
    ('classic', r'^  // ---- 클래식 '),
    ('ost', r'^  // ---- 영화음악 '),
    ('event', r'^  // ---- 행사용 '),
    ('military', r'^  // ---- 군가 '),
    ('ai', r'^  // ---- AI 인기곡 '),
]
LABEL = {'new': '요즘 노래', '7080': '7080', '90s': '90년대', '2000s': '2000년대', 'trot': '트로트', 'classic': '클래식',
         'ost': '영화음악', 'event': '행사용', 'military': '군가', 'ai': 'AI 인기곡'}
def jlen(s):
    """자바스크립트 문자열 길이(UTF-16 단위). 이모지는 2로 셈."""
    return len(str(s).encode('utf-16-le')) // 2

def jcut(s, n):
    s = str(s)
    while jlen(s) > n:
        s = s[:-1]
    return s.rstrip()

ALT_BAD = re.compile(r'노래방|karaoke|가라오케|반주|\bMR\b|\binst', re.I)

def N(s):
    return re.sub(r'[^0-9a-z가-힣]', '', (s or '').lower())

def N0(s):
    return N(re.sub(r'\(.*?\)|\[.*?\]', '', s or ''))

def q(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'

def clean_comment(s):
    return re.sub(r'[\r\n]+', ' ', str(s or '')).replace('*/', '* /')

def run(cmd, cwd=None, check=True):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if check and p.returncode != 0:
        raise RuntimeError('명령 실패(%d): %s\n%s' % (p.returncode, ' '.join(cmd[:4]), (p.stderr or p.stdout)[-800:]))
    return p

# ---------------- 분류 규칙 ----------------
def game_cat(p):
    c = p.get('category')
    if c in ('foreign', 'kids'):
        return 'new'
    if c == 'gagok':
        return 'classic'
    if c in ('new', '7080', '90s', '2000s', 'trot', 'classic', 'ost', 'event', 'military', 'ai'):
        return c
    return None

def shorten(text, limit, alias):
    """limit 자를 넘으면 괄호 앞부분·앞 토막을 쓰고 원래 이름은 alias 에 넣는다(30자 이하일 때)."""
    t = (text or '').strip()
    if jlen(t) <= limit:
        return t
    cands = []
    m = re.match(r'^(.*?)\s*\(', t)
    if m and m.group(1).strip():
        cands.append(m.group(1).strip())
        inner = re.findall(r'\(([^()]*)\)', t)
        cands += [x.strip() for x in inner]
    cands.append(jcut(t, limit))
    pick = next((c for c in cands if 0 < jlen(c) <= limit), jcut(t, limit))
    if jlen(t) <= 30 and t not in alias:
        alias.append(t)
    else:
        for x in re.findall(r'\(([^()]*)\)', t):
            x = x.strip()
            if x and jlen(x) <= 30 and x not in alias and x != pick:
                alias.append(x)
    return pick

def convert(rec, observed_day):
    """배치 레코드 → 게임 곡 dict (+ 메모). 반환 (song, notes) 또는 (None, 이유)."""
    p = rec.get('payload', rec)
    notes = []
    cat = game_cat(p)
    if not cat:
        return None, '알 수 없는 분류 %r' % p.get('category')
    alias = [a for a in (p.get('alias') or []) if isinstance(a, str) and a.strip()]
    alias = [a.strip() for a in alias]
    title = shorten(p.get('title'), 30, alias)
    artist = shorten(p.get('artist'), 30, alias)
    if p.get('category') == 'kids' and '동요' not in alias:
        alias.append('동요')
    if p.get('category') == 'gagok' and '가곡' not in alias:
        alias.append('가곡')
    alias = [a for i, a in enumerate(alias) if jlen(a) <= 30 and not re.search('[<>]', a) and a not in alias[:i] and a not in (title,)]
    if title != p.get('title') or artist != p.get('artist'):
        notes.append('30자 규칙에 맞춰 줄임: %s / %s → %s / %s' % (p.get('title'), p.get('artist'), title, artist))
    appr = p.get('video_source') == '감상용' or bool(p.get('appr'))
    s = {'title': title, 'artist': artist, 'cat': cat}
    if p.get('country'):
        s['country'] = p['country']
    if appr:
        s['appr'] = True
    if p.get('ballad'):
        s['ballad'] = True
    if appr:
        vid = p.get('video_id')
        if not vid:
            return None, '감상용인데 video_id 없음'
        s['ky'] = vid; s['kyv'] = vid   # PR #567: 감상용 영상은 ky·kyv 에 넣음(게임 규칙: ky 또는 tj 필수)
    else:
        if p.get('ky'):
            s['ky'] = p['ky']
            if p.get('kyv'):
                s['kyv'] = p['kyv']
        if p.get('tj'):
            s['tj'] = p['tj']
        if not (s.get('ky') or s.get('tj')):
            return None, '금영·태진 반주 번호 없음'
    if alias:
        s['alias'] = alias
    alts = []; dropped = []
    for a in p.get('alts') or []:
        i = a.get('id')
        t = (a.get('title') or '').strip(); au = (a.get('author') or '').strip()
        if not i or not re.fullmatch(r'[\w-]{11}', i):
            dropped.append('번호 형식'); continue
        if i in BLOCK:
            dropped.append('차단목록 ' + i); continue
        if i in (s.get('ky'), s.get('tj'), s.get('kyv')):
            dropped.append('반주와 같음 ' + i); continue
        if ALT_BAD.search(t):
            dropped.append('반주 영상 ' + i); continue
        if not t or not au:
            dropped.append('제목·올린이 없음 ' + i); continue
        if jlen(t) > 80:
            t = jcut(t, 80); notes.append('대체영상 제목 80자로 줄임 ' + i)
        if jlen(au) > 40:
            au = jcut(au, 40); notes.append('대체영상 올린이 40자로 줄임 ' + i)
        t = t.replace('<', '(').replace('>', ')'); au = au.replace('<', '(').replace('>', ')')
        alts.append({'id': i, 'title': t, 'author': au, 'views': a.get('views')})
    alts.sort(key=lambda a: -(a.get('views') or 0))
    s['_alts'] = alts[:10]
    s['_src'] = p.get('video_source')
    s['_orig'] = (p.get('title'), p.get('artist'), p.get('category'))
    s['_day'] = observed_day
    if dropped:
        notes.append('대체영상 제외: ' + ', '.join(dropped))
    return s, notes

def fmt_song(s):
    parts = ['title: ' + q(s['title']), 'artist: ' + q(s['artist']), 'cat: ' + q(s['cat'])]
    for k in ('country',):
        if s.get(k):
            parts.append('%s: %s' % (k, q(s[k])))
    if s.get('ballad'):
        parts.append('ballad: true')
    if s.get('appr'):
        parts.append('appr: true')
    for k in ('ky', 'kyv', 'tj'):
        if s.get(k):
            parts.append('%s: %s' % (k, q(s[k])))
    if s.get('alias'):
        parts.append('alias: [' + ', '.join(q(a) for a in s['alias']) + ']')
    head = '  { ' + ', '.join(parts)
    src = s.get('_src')
    label = '감상용' if src == '감상용' else ('금영' if src == 'KY' else '태진')
    alts = s.get('_alts') or []
    if not alts:
        return [head + ' }, // %s: %s' % (label, clean_comment(s['title']))]
    d = s.get('_day') or ''
    day = '%s-%s-%s' % (d[:4], d[4:6], d[6:8]) if len(d) == 8 else d
    lines = [head + ', alts: [ // %s: %s' % (label, clean_comment(s['title'])),
             '    // 다른 영상 (노래방 반주 아님): 조회수 많은 순, %s 읽은 공개 조회수' % day]
    for a in alts:
        v = a.get('views')
        lines.append('    { id: %s, title: %s, author: %s },%s' % (q(a['id']), q(a['title']), q(a['author']), (' // %s회' % format(int(v), ',')) if v else ''))
    lines.append('  ] },')
    return lines

# ---------------- songs.js 읽기 ----------------
def parse_songs(src):
    songs = []
    lines = src.split('\n')
    i = 0
    while i < len(lines):
        m = re.match(r'  \{ title: "((?:[^"\\]|\\.)*)", artist: "((?:[^"\\]|\\.)*)"', lines[i])
        if m:
            j = i
            while j < len(lines) and not re.search(r'\] \},|\},(\s*//.*)?$', lines[j]):
                j += 1
            block = '\n'.join(lines[i:j + 1])
            head = lines[i].split('//')[0]
            ids = set(re.findall(r'\b(?:ky|kyv|tj): "([\w-]{11})"', head))
            alts = set(re.findall(r'\{ id: "([\w-]{11})"', '\n'.join(lines[i + 1:j + 1])))
            songs.append(dict(title=m.group(1), artist=m.group(2), ids=ids, alts=alts))
            i = j + 1
        else:
            i += 1
    return songs

def section_bounds(lines):
    idx = {}
    for n, (cat, rx) in enumerate(SECTIONS):
        for i, l in enumerate(lines):
            if re.match(rx, l):
                idx[cat] = i; break
    end = next((i for i, l in enumerate(lines) if l.startswith('];')), len(lines))
    order = sorted(idx.items(), key=lambda kv: kv[1])
    b = {}
    for k, (cat, start) in enumerate(order):
        stop = order[k + 1][1] if k + 1 < len(order) else end
        b[cat] = (start, stop)
    return b

def insert(src, songs_by_cat, day):
    lines = src.split('\n')
    b = section_bounds(lines)
    missing = [c for c in songs_by_cat if c not in b]
    if missing:
        raise RuntimeError('songs.js 에 구역 머리글이 없음: %s' % missing)
    # 뒤에서부터 넣어야 앞 구역 위치가 안 밀림
    for cat, (start, stop) in sorted(b.items(), key=lambda kv: -kv[1][0]):
        add = songs_by_cat.get(cat) or []
        if not add:
            continue
        at = stop
        while at > start and lines[at - 1].strip() == '':
            at -= 1
        block = []
        for s in add:
            block += fmt_song(s)
        lines[at:at] = block
    # 구역 곡수 머리글 고치기
    b2 = section_bounds(lines)
    counts = {}
    for cat, (start, stop) in b2.items():
        n = sum(1 for l in lines[start + 1:stop] if l.startswith('  { title: '))
        counts[cat] = n
        lines[start] = re.sub(r'\(\d+곡', '(%d곡' % n, lines[start], count=1)
    total = sum(1 for l in lines if l.startswith('  { title: '))
    d = '%s-%s-%s' % (day[:4], day[4:6], day[6:8])
    if lines and lines[0].startswith('// 노래방 곡 목록 ('):
        lines[0] = re.sub(r'\)\. 반주는', ' → %s %d곡). 반주는' % (d, total), lines[0], count=1) if '→ %s %d곡' % (d, total) not in lines[0] else lines[0]
    return '\n'.join(lines), counts, total

def bump_versions(root, total, day):
    """PR #567 처럼 캐시 문자열을 올림. 바뀐 파일 목록 반환."""
    changed = []
    p = os.path.join(root, 'parking/games/karaoke/index.html')
    if os.path.exists(p):
        s = open(p, encoding='utf-8').read()
        m = re.search(r'songs\.js\?v=(\d+)-songs-(\d+)', s)
        if m:
            s = s.replace(m.group(0), 'songs.js?v=%d-songs-%d' % (int(m.group(1)) + 1, total));
        open(p, 'w', encoding='utf-8').write(s); changed.append('parking/games/karaoke/index.html')
    p = os.path.join(root, 'parking/app.js')
    ver = None
    if os.path.exists(p):
        s = open(p, encoding='utf-8').read()
        m = re.search(r"VERSION: 'T(\d+)\.(\d+)\.(\d+)([^']*)'", s)
        if m:
            ver = 'T%s.%s.%d-karaoke-songs-daily' % (m.group(1), m.group(2), int(m.group(3)) + 1)
            s = s.replace(m.group(0), "VERSION: '%s'" % ver)
        m2 = re.search(r'games/karaoke/index\.html\?v=(\d+)', s)
        if m2:
            s = s.replace(m2.group(0), 'games/karaoke/index.html?v=%d' % (int(m2.group(1)) + 1))
        open(p, 'w', encoding='utf-8').write(s); changed.append('parking/app.js')
    p = os.path.join(root, 'parking/home.html')
    if os.path.exists(p) and ver:
        s = open(p, encoding='utf-8').read()
        s = re.sub(r'styles\.css\?v=[^"\']+', 'styles.css?v=' + ver[1:], s, count=1)
        s = re.sub(r'app\.js\?v=[^"\']+', 'app.js?v=' + ver[1:], s, count=1)
        open(p, 'w', encoding='utf-8').write(s); changed.append('parking/home.html')
    return changed, ver

# ---------------- 본체 ----------------
def load_batches(paths):
    recs = []
    for p in paths:
        d = re.search(r'(\d{8})', os.path.basename(p))
        for r in json.load(open(p, encoding='utf-8')):
            recs.append((d.group(1) if d else '', r, os.path.basename(p)))
    return recs

def plan(songs_src, batches, block_extra=()):
    existing = parse_songs(songs_src)
    ex_keys = {N(s['title']) + '|' + N(s['artist']) for s in existing}
    ex_t = {N(s['title']) for s in existing} | {N0(s['title']) for s in existing}
    ex_ids = set().union(*[s['ids'] | s['alts'] for s in existing]) if existing else set()
    added = []; skipped = []; notes_all = []
    by_cat = {}
    seen_keys = set(); seen_ids = set()
    for day, rec, fn in batches:
        s, notes = convert(rec, day)
        p = rec.get('payload', rec)
        name = '%s / %s' % (p.get('title'), p.get('artist'))
        if s is None:
            skipped.append(dict(batch=fn, song=name, reason=notes)); continue
        k = N(p.get('title')) + '|' + N(p.get('artist'))
        k2 = N(s['title']) + '|' + N(s['artist'])
        ids = {s.get('ky'), s.get('kyv'), s.get('tj')} - {None}
        why = None
        if k in ex_keys or k2 in ex_keys:
            why = 'songs.js 에 같은 제목+가수'
        elif ids & ex_ids:
            why = 'songs.js 에 같은 영상 번호 %s' % sorted(ids & ex_ids)
        elif p.get('category') not in ('new', '2000s', '90s', '7080', 'trot') and (N(p.get('title')) in ex_t or N0(p.get('title')) in ex_t):
            why = 'songs.js 에 같은 제목(외국·감상용·가곡 등은 제목만으로도 중복 판단)'
        elif k in seen_keys or k2 in seen_keys:
            why = '이번 묶음 안에서 중복'
        elif ids & seen_ids:
            why = '이번 묶음 안에서 같은 영상 번호'
        if why:
            skipped.append(dict(batch=fn, song=name, reason=why)); continue
        # 대체영상: 목록 전체·이번 묶음에서 한 번만
        keep = []
        for a in s['_alts']:
            if a['id'] in ex_ids or a['id'] in seen_ids or a['id'] in ids:
                notes = (notes if isinstance(notes, list) else []) + ['대체영상 중복 제외 ' + a['id']]
                continue
            keep.append(a)
        s['_alts'] = keep
        seen_keys |= {k, k2}; seen_ids |= ids | {a['id'] for a in keep}
        by_cat.setdefault(s['cat'], []).append(s)
        added.append(dict(batch=fn, song=name, cat=s['cat'], orig_cat=p.get('category'), appr=bool(s.get('appr')), alts=len(keep)))
        if notes:
            notes_all.append(dict(song=name, notes=notes))
    return by_cat, added, skipped, notes_all, len(existing)

def pr_body(days, before, total, added, skipped, notes, ver, tests):
    from collections import Counter
    c = Counter(a['cat'] for a in added)
    L = ['## 요약',
         '%s 일일 노래 %d곡을 게임 노래방 목록에 넣었습니다. %d곡 → **%d곡** (+%d).%s' % (', '.join(days), len(added), before, total, total - before, (' 판 **%s**.' % ver) if ver else ''),
         '', '현재 main `songs.js`와 제목+가수, 영상 번호(금영·태진·화면 안·다른 영상)를 다시 맞춰 보았고, 겹치는 곡 %d곡은 넣지 않았습니다.' % len(skipped),
         '', '감상용은 기존처럼 `appr: true` 입니다. 한국 가곡은 별칭 `가곡`, 동요는 별칭 `동요`를 달고, 외국곡·동요는 요즘 노래(`new`)에 넣었습니다.', '',
         '## 분류', '| 메뉴 | 수 | 곡 |', '| --- | --- | --- |']
    for cat in ['new', '7080', '90s', '2000s', 'trot', 'classic', 'ost', 'event', 'military', 'ai']:
        if c.get(cat):
            names = [a['song'].split(' / ')[0] + ('(감상용)' if a['appr'] else '') for a in added if a['cat'] == cat]
            L.append('| %s | %d | %s |' % (LABEL[cat], c[cat], ', '.join(names)))
    if skipped:
        L += ['', '## 넣지 않은 곡'] + ['- %s (%s): %s' % (s['song'], s['batch'], s['reason']) for s in skipped]
    if notes:
        L += ['', '## 표기 정리'] + ['- %s: %s' % (n['song'], '; '.join(n['notes'])) for n in notes]
    L += ['', '## 시험'] + (['- ' + t for t in tests] if tests else ['- (시험 결과 없음)'])
    L += ['', '병합하지 않습니다. 병합은 한영님 승인 뒤에만 합니다.', '', '— 수집기 3호 노래수집기 (kara_pr.py 자동 생성)']
    return '\n'.join(L)

def run_tests(root):
    out = []
    t = os.path.join(root, 'tools/test-parking-karaoke-rules.js')
    if os.path.exists(t) and shutil.which('node'):
        p = run(['node', 'tools/test-parking-karaoke-rules.js'], cwd=root, check=False)
        txt = (p.stdout or '') + (p.stderr or '')
        m = re.search(r'(?:#|ℹ) pass (\d+)', txt); f = re.search(r'(?:#|ℹ) fail (\d+)', txt)
        out.append('`node tools/test-parking-karaoke-rules.js` — 통과 %s / 실패 %s (종료코드 %d)' % (m.group(1) if m else '?', f.group(1) if f else '?', p.returncode))
    return out

def main():
    ap = argparse.ArgumentParser(description='노래방 배치 → Jiju-01 songs.js PR 생성(병합 안 함). 기본은 미리보기.')
    ap.add_argument('--batches', nargs='+', required=True, help='배치 JSON 파일들')
    ap.add_argument('--repo-dir', help='미리보기용 저장소 사본(읽기만 함). 없으면 gh 로 main 을 임시 폴더에 받음')
    ap.add_argument('--out', default=None, help='미리보기 결과 폴더')
    ap.add_argument('--create-pr', action='store_true', help='실제로 브랜치를 올리고 PR 을 만듦(병합은 안 함)')
    ap.add_argument('--day', default=None, help='PR 날짜 표기 YYYYMMDD (기본: 마지막 배치 날짜)')
    ap.add_argument('--work', default=None, help='작업 폴더')
    a = ap.parse_args()
    batches = load_batches(a.batches)
    days = sorted({d for d, _, _ in batches if d})
    day = a.day or (days[-1] if days else datetime.datetime.now(KST).strftime('%Y%m%d'))
    work = a.work or tempfile.mkdtemp(prefix='kara_pr_')
    os.makedirs(work, exist_ok=True)
    if a.create_pr:
        repo = os.path.join(work, 'repo')
        if os.path.exists(repo):
            raise SystemExit('작업 폴더에 repo 가 이미 있음: ' + repo)
        run(['gh', 'repo', 'clone', REPO, repo, '--', '--depth', '1', '--branch', 'main'])
    elif a.repo_dir:
        repo = os.path.join(work, 'repo_preview')
        if os.path.exists(repo):
            shutil.rmtree(repo)
        shutil.copytree(a.repo_dir, repo, ignore=shutil.ignore_patterns('.git'))
    else:
        repo = os.path.join(work, 'repo_preview')
        os.makedirs(repo, exist_ok=True)
        for f in (SONGS, 'parking/games/karaoke/index.html', 'parking/app.js', 'parking/home.html'):
            dst = os.path.join(repo, f); os.makedirs(os.path.dirname(dst), exist_ok=True)
            open(dst, 'w', encoding='utf-8').write(run(['gh', 'api', 'repos/%s/contents/%s?ref=main' % (REPO, f), '-H', 'Accept: application/vnd.github.raw']).stdout)
    src = open(os.path.join(repo, SONGS), encoding='utf-8').read()
    by_cat, added, skipped, notes, before = plan(src, batches)
    new_src, counts, total = insert(src, by_cat, day)
    open(os.path.join(repo, SONGS), 'w', encoding='utf-8').write(new_src)
    changed, ver = bump_versions(repo, total, day)
    tests = run_tests(repo)
    body = pr_body(days, before, total, added, skipped, notes, ver, tests)
    title = '노래방: %s 일일 +%d곡 (%d곡)%s' % ('·'.join(d[4:6] + '/' + d[6:8] for d in days), len(added), total, (' · ' + ver.split('-')[0]) if ver else '')
    out = a.out or os.path.join(work, 'preview')
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'songs.js'), 'w', encoding='utf-8').write(new_src)
    json.dump(dict(days=days, before=before, after=total, added=added, skipped=skipped, notes=notes, counts=counts, tests=tests, title=title), open(os.path.join(out, 'plan.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(out, 'pr_body.md'), 'w', encoding='utf-8').write(body)
    res = dict(mode='create-pr' if a.create_pr else 'dry-run', before=before, after=total, added=len(added), skipped=len(skipped), title=title, preview=out, tests=tests)
    if a.create_pr:
        # v3.2.0: 열린 노래방 PR(브랜치 bot3/karaoke-* 또는 karaoke/*, 제목 '노래방:')이 있으면 새로 만들지 않음(중복 방지).
        # 목록을 확인하지 못해도 만들지 않음. 병합은 하지 않음.
        opens = None
        try:
            lp = run(['gh', 'pr', 'list', '-R', REPO, '--state', 'open', '--limit', '100', '--json', 'number,title,headRefName,url'], check=False)
            if lp.returncode == 0:
                opens = [r for r in json.loads(lp.stdout or '[]')
                         if (r.get('headRefName') or '').lower().startswith(('bot3/karaoke-', 'karaoke/'))
                         or (r.get('title') or '').strip().startswith('노래방:') or (r.get('title') or '').strip().startswith('노래방 :')]
        except Exception:
            opens = None
        if not added:
            res['result'] = '넣을 곡이 없어 PR 을 만들지 않음'
        elif opens is None:
            res['result'] = '열린 PR 목록을 확인하지 못해 PR 을 만들지 않음'
        elif opens:
            res['result'] = '열린 노래방 PR 이 있어 PR 을 만들지 않음(중복 방지)'
            res['open_karaoke_prs'] = opens
        else:
            br = 'karaoke/daily-%s' % '-'.join(days)
            run(['git', 'checkout', '-b', br], cwd=repo)
            run(['git', 'add', SONGS] + changed, cwd=repo)
            run(['git', '-c', 'user.name=bidguard-karaoke', '-c', 'user.email=noreply@localhost', 'commit', '-m', title], cwd=repo)
            run(['git', 'push', '-u', 'origin', br], cwd=repo)
            bf = os.path.join(out, 'pr_body.md')
            p = run(['gh', 'pr', 'create', '-R', REPO, '--base', 'main', '--head', br, '--title', title, '--body-file', bf], cwd=repo)
            res['pr_url'] = p.stdout.strip(); res['branch'] = br
        res['merge'] = '하지 않음(한영님 승인 후 병합)'
    print(json.dumps(res, ensure_ascii=False, indent=1))

if __name__ == '__main__':
    main()
