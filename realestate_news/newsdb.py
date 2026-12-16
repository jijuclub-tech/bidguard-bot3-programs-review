# -*- coding: utf-8 -*-
"""기사 DB(SQLite) + 구글뉴스 링크 원문 주소 풀기 + 기자 바이라인 찾기 (표준 라이브러리만)."""
import csv, html, json, os, re, sqlite3, time, urllib.parse, urllib.request, urllib.error, base64
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY AUTOINCREMENT, press TEXT UNIQUE NOT NULL, domain TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS reporters(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, press TEXT NOT NULL DEFAULT '', email TEXT DEFAULT '',
  first_seen TEXT, last_seen TEXT, article_count INTEGER DEFAULT 0, UNIQUE(name, press));
CREATE TABLE IF NOT EXISTS articles(
  id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL, gnews_link TEXT DEFAULT '', title TEXT, press TEXT DEFAULT '',
  reporter TEXT DEFAULT '', reporter_email TEXT DEFAULT '', reporter_status TEXT DEFAULT '미확인', reporter_source TEXT DEFAULT '',
  published_at TEXT, collected_at TEXT, run TEXT, query TEXT DEFAULT '', company TEXT DEFAULT '', sector TEXT DEFAULT '',
  risk_flags TEXT DEFAULT '', snippet TEXT DEFAULT '', url_status TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_articles_collected ON articles(collected_at);
"""

def open_db(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    migrate(con)
    return con

def clean_url(u):
    try:
        p = urlparse(u)
        q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not (k.lower().startswith("utm_") or k.lower() in ("fbclid", "gclid", "ref", "from"))]
        return urlunparse((p.scheme, p.netloc.lower(), p.path, p.params, urlencode(q), ""))
    except Exception:
        return u

# ---------- 구글뉴스 링크 -> 원문 주소 ----------
def _http(url, timeout=10, data=None, headers=None, maxbytes=700000, stop_re=None):
    h = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ctype = r.headers.get("Content-Type", "") or ""
        buf = b""
        while len(buf) < maxbytes:
            ch = r.read(32768)
            if not ch: break
            buf += ch
            if stop_re and stop_re.search(buf.decode("latin-1")): break
        final = r.geturl()
    return buf, ctype, final

_SIG = re.compile(r'data-n-a-sg="([^"]+)"')
_TS = re.compile(r'data-n-a-ts="([^"]+)"')

def resolve_gnews(link):
    """돌려주는 값: (원문 주소 또는 '', 상태)"""
    try:
        gid = link.split("/articles/")[1].split("?")[0]
    except Exception:
        return "", "no-id"
    # 옛 형식은 base64 안에 주소가 그대로 들어 있다
    try:
        raw = base64.urlsafe_b64decode(gid + "=" * (-len(gid) % 4))
        m = re.search(rb"https?://[\x21-\x7e]+", raw)
        if m and not raw.startswith(b"\x08\x13\x22" + b"AU_yq"): 
            return m.group(0).decode("ascii", "ignore"), "b64"
    except Exception:
        pass
    try:
        buf, _, _ = _http("https://news.google.com/rss/articles/" + gid, timeout=15, maxbytes=900000,
                          stop_re=re.compile(r'data-n-a-ts="[^"]+"'))
        h = buf.decode("utf-8", "replace")
        sig = _SIG.search(h); ts = _TS.search(h)
        if not (sig and ts): return "", "no-sig"
        inner = json.dumps(["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                                           "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts.group(1)), sig.group(1)])
        body = urllib.parse.urlencode({"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])}).encode()
        time.sleep(1.0)
        buf, _, _ = _http("https://news.google.com/_/DotsSplashUi/data/batchexecute", timeout=15, data=body,
                          headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        t = buf.decode("utf-8", "replace")
        m = re.search(r'garturlres\\",\\"(https?://.+?)\\"', t)
        if not m: return "", "no-url"
        u = json.loads('"' + m.group(1) + '"')
        u = re.sub(r"\\u([0-9a-fA-F]{4})", lambda mm: chr(int(mm.group(1), 16)), u)
        return u, "batch"
    except urllib.error.HTTPError as e:
        return "", "http%s" % e.code
    except Exception as e:
        return "", type(e).__name__

# ---------- 기사 페이지 -> 기자 ----------
_BAD_NAME = set("취재 사진 영상 담당 본지 수습 인턴 현직 종합 그래픽 편집 단독 특별 지역 경제 정치 사회 부동산 온라인 인터넷 편집국 디지털 통신원 국제 문화 전문 자체 해당 일간 익명 제보 공동 이하 해외 현지 선임 수석 논설 정책 산업 금융 건설 증권 투자 법조 기획 재계 생활 데일리 뉴스 연합 방송 신문 일보 기자단 시민 주민 독자 미국 한국 중국 일본 러시아 영국 독일 프랑스 관리자 운영자 작성자 글쓴이".split())
_OUTLET = re.compile(r"(뉴스|신문|일보|방송|편집국|미디어|저널|타임스|투데이|경제|통신|닷컴|\.com|\.co\.kr|\.kr|news|times|admin|관리자|운영|기사제공|연합|온라인|웹)", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
_META_KEYS = ["author", "dable:author", "article:author", "og:article:author", "byl", "sailthru.author", "twitter:creator", "article:author_name", "parsely-author", "dc.creator"]
_ROLE = r"(?:선임|수석|논설|편집|전문|연구|상임|명예|객원)?\s?(?:기자|특파원|위원|칼럼니스트)"
_BYLINE = re.compile(r"(?<![가-힣])([가-힣]{2,4})\s*" + _ROLE + r"(?![가-힣])")

def _decode(buf, ctype):
    cs = None
    m = re.search(r"charset=([\w\-]+)", ctype or "", re.I)
    if m: cs = m.group(1)
    if not cs:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w\-]+)", buf[:4000], re.I)
        if m: cs = m.group(1).decode("ascii", "ignore")
    for c in (cs, "utf-8", "euc-kr", "cp949"):
        if not c: continue
        try: return buf.decode(c)
        except Exception: continue
    return buf.decode("utf-8", "replace")

def _names_from_value(v, press):
    out = []
    v = html.unescape(v or "").strip()
    if not v or v.startswith("http"): return out
    for part in re.split(r"[,/|·&;]|\s+and\s+|\s{2,}", v):
        part = re.sub(_ROLE + r"$", "", part.strip()).strip()
        part = re.sub(r"\s+(기자|특파원)$", "", part)
        if not part or len(part) > 12 or len(part) < 2: continue
        if press and (part == press or press in part): continue
        if _OUTLET.search(part) or part in _BAD_NAME: continue
        if re.search(r"[0-9@]", part): continue
        if re.fullmatch(r"[가-힣]{2,4}", part) or re.fullmatch(r"[A-Za-z][A-Za-z .'\-]{2,30}", part):
            out.append(part)
    return out

def parse_page(h, press):
    """돌려주는 값: dict(names, email, how, snippet). 못 찾으면 names=[] (추측 금지)"""
    res = {"names": [], "email": "", "how": "", "snippet": ""}
    metas = {}
    for m in re.finditer(r"<meta\s+[^>]*>", h[:300000], re.I):
        tag = m.group(0)
        k = re.search(r'(?:name|property)\s*=\s*["\']([^"\']+)["\']', tag, re.I)
        v = re.search(r'content\s*=\s*"([^"]*)"|content\s*=\s*\'([^\']*)\'', tag, re.I)
        if k and v: metas.setdefault(k.group(1).lower(), v.group(1) if v.group(1) is not None else v.group(2))
    d = metas.get("og:description") or metas.get("description") or ""
    res["snippet"] = re.sub(r"\s+", " ", html.unescape(d)).strip()[:200]
    for key in _META_KEYS:
        if key in metas:
            ns = _names_from_value(metas[key], press)
            if ns: res["names"], res["how"] = ns, "meta:" + key; break
    if not res["names"]:
        for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)<\/script>', h, re.I | re.S):
            try: data = json.loads(html.unescape(m.group(1)).strip())
            except Exception: continue
            stack = [data]; names = []
            while stack:
                x = stack.pop()
                if isinstance(x, list): stack.extend(x)
                elif isinstance(x, dict):
                    if "@graph" in x: stack.append(x["@graph"])
                    a = x.get("author")
                    for it in (a if isinstance(a, list) else [a]):
                        if isinstance(it, dict):
                            if it.get("@type") == "Organization": continue
                            names += _names_from_value(it.get("name", ""), press)
                            if it.get("email"): res["email"] = res["email"] or str(it["email"])
                        elif isinstance(it, str): names += _names_from_value(it, press)
            if names: res["names"], res["how"] = names, "jsonld"; break
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", h, flags=re.I | re.S)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))
    if not res["names"]:
        # 본문 앞쪽 1500자·뒤쪽 1500자의 "OOO 기자" 형태만 인정
        for seg in (text[:1500], text[-1500:]):
            for m in _BYLINE.finditer(seg):
                n = m.group(1)
                if n in _BAD_NAME or n[-2:] in ("취재", "담당") or (press and n in press): continue
                res["names"], res["how"] = [n], "text"; break
            if res["names"]: break
    if res["names"] and not res["email"]:
        # 바이라인 근처 이메일만 (이름 앞뒤 80자)
        for seg in (text[:1800], text[-1800:]):
            for n in res["names"]:
                i = seg.find(n)
                if i >= 0:
                    em = _EMAIL.search(seg[max(0, i - 40): i + 100])
                    if em: res["email"] = em.group(0); break
            if res["email"]: break
    return res

def fetch_byline(url, press):
    try:
        buf, ctype, final = _http(url, timeout=10, maxbytes=450000)
        h = _decode(buf, ctype)
        r = parse_page(h, press); r["final"] = final; r["status"] = "ok"
        return r
    except urllib.error.HTTPError as e:
        return {"names": [], "email": "", "how": "", "snippet": "", "final": url, "status": "http%s" % e.code}
    except Exception as e:
        return {"names": [], "email": "", "how": "", "snippet": "", "final": url, "status": type(e).__name__}

# ---------- DB 쓰기 ----------
def domain_of(u):
    try: return urlparse(u).netloc.lower().replace("www.", "")
    except Exception: return ""

def url_exists(con, url):
    return con.execute("SELECT 1 FROM articles WHERE url=?", (url,)).fetchone() is not None

def save_article(con, a, run, collected):
    press = a.get("source", "")
    if press:
        con.execute("INSERT OR IGNORE INTO sources(press, domain) VALUES(?,?)", (press, domain_of(a["url"])))
        if domain_of(a["url"]) and "news.google" not in a["url"]:
            con.execute("UPDATE sources SET domain=? WHERE press=? AND (domain='' OR domain IS NULL)", (domain_of(a["url"]), press))
    names = a.get("reporters", [])
    status = "확인" if names else "미확인"
    try:
        con.execute("""INSERT INTO articles(url,gnews_link,title,press,reporter,reporter_email,reporter_status,reporter_source,published_at,
                       collected_at,run,query,company,sector,risk_flags,snippet,url_status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (a["url"], a["link"], a["title"], press, ", ".join(names), a.get("reporter_email", ""), status, a.get("reporter_how", ""),
                     a["pub_kst"], collected, run, ", ".join(a["topics"]), ", ".join(a["companies"]), ", ".join(a["sectors"]),
                     ", ".join(a["risk_words"]) or ("사기 주제" if a["topics"] else ""), a.get("snippet", ""), a.get("url_status", "")))
    except sqlite3.IntegrityError:
        return False
    for n in names:
        row = con.execute("SELECT id FROM reporters WHERE name=? AND press=?", (n, press)).fetchone()
        if row:
            con.execute("UPDATE reporters SET last_seen=?, article_count=article_count+1, email=CASE WHEN email='' THEN ? ELSE email END WHERE id=?",
                        (collected, a.get("reporter_email", ""), row[0]))
        else:
            con.execute("INSERT INTO reporters(name,press,email,first_seen,last_seen,article_count) VALUES(?,?,?,?,?,1)",
                        (n, press, a.get("reporter_email", ""), collected, collected))
    return True

def export_csv(con, path, day):
    cur = con.execute("""SELECT id,collected_at,run,published_at,press,reporter,reporter_email,reporter_status,reporter_source,title,url,
                         company,sector,query,risk_flags,snippet FROM articles WHERE substr(collected_at,1,10)=? ORDER BY id""", (day,))
    rows = cur.fetchall(); cols = [d[0] for d in cur.description]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(cols); w.writerows(rows)
    return len(rows)

# ---------- 중복 ----------
SIM_TH = 0.5

_PREFIX = re.compile(r"^(\s*[\[\(<【〈][^\]\)>】〉]{1,12}[\]\)>】〉]\s*)+")
_SUFFIX = re.compile(r"(\s*[\[\(<【〈][^\]\)>】〉]{1,12}[\]\)>】〉])+\s*$")

def norm_title(t):
    t = html.unescape(t or "")
    t = _PREFIX.sub("", t); t = _SUFFIX.sub("", t)
    return re.sub(r"[\s\W_]+", "", t, flags=re.UNICODE).lower()

def bigrams(s):
    return set(s[i:i + 2] for i in range(len(s) - 1)) if len(s) > 1 else set(s)

def jaccard(a, b):
    if not a or not b: return 0.0
    return len(a & b) / float(len(a | b))

def migrate(con):
    cols = [r[1] for r in con.execute("PRAGMA table_info(articles)")]
    if "dup_count" not in cols:
        con.execute("ALTER TABLE articles ADD COLUMN dup_count INTEGER DEFAULT 0")
    if "ai_summary" not in cols:
        con.execute("ALTER TABLE articles ADD COLUMN ai_summary TEXT DEFAULT ''")
    if "ai_source" not in cols:
        con.execute("ALTER TABLE articles ADD COLUMN ai_source TEXT DEFAULT ''")
    if "excluded" not in cols:
        con.execute("ALTER TABLE articles ADD COLUMN excluded INTEGER DEFAULT 0")
    if "exclude_reason" not in cols:
        con.execute("ALTER TABLE articles ADD COLUMN exclude_reason TEXT DEFAULT ''")
    con.executescript("""CREATE TABLE IF NOT EXISTS duplicates(
      id INTEGER PRIMARY KEY AUTOINCREMENT, dup_url TEXT UNIQUE NOT NULL, dup_title TEXT, press TEXT DEFAULT '', reporter TEXT DEFAULT '',
      published_at TEXT, collected_at TEXT, primary_article_id INTEGER NOT NULL, similarity REAL, match_kind TEXT DEFAULT '');
      CREATE INDEX IF NOT EXISTS ix_dup_primary ON duplicates(primary_article_id);""")
    con.commit()

def _ts(s):
    from datetime import datetime
    try: return datetime.strptime(s, "%Y-%m-%d %H:%M:%S").timestamp()
    except Exception: return None

def load_primaries(con, now_epoch, hours=60):
    out = []
    for id_, title, pub, col in con.execute("SELECT id,title,published_at,collected_at FROM articles ORDER BY id DESC LIMIT 3000"):
        ts = _ts(pub) or _ts(col)
        if ts and now_epoch - ts <= hours * 3600:
            nt = norm_title(title); out.append({"id": id_, "nt": nt, "bg": bigrams(nt), "ts": ts})
    return out

def find_primary(prims, title, pub_str, now_epoch):
    """돌려주는 값: (primary_id, 점수, 종류) 또는 (None, 최고점수, '')"""
    nt = norm_title(title); bg = bigrams(nt); ts = _ts(pub_str) or now_epoch
    best = (None, 0.0, "")
    for p in prims:
        if abs(p["ts"] - ts) > 48 * 3600: continue
        s = 1.0 if (nt and nt == p["nt"]) else jaccard(bg, p["bg"])
        if s > best[1]: best = (p["id"], s, "제목동일" if s == 1.0 else "제목유사")
    if best[1] >= SIM_TH: return best
    return (None, best[1], "")

def url_known(con, url):
    return (con.execute("SELECT 1 FROM articles WHERE url=?", (url,)).fetchone() is not None or
            con.execute("SELECT 1 FROM duplicates WHERE dup_url=?", (url,)).fetchone() is not None)

def save_duplicate(con, url, title, press, reporters, pub, collected, pid, sim, kind):
    try:
        con.execute("INSERT INTO duplicates(dup_url,dup_title,press,reporter,published_at,collected_at,primary_article_id,similarity,match_kind) VALUES(?,?,?,?,?,?,?,?,?)",
                    (url, title, press, ", ".join(reporters), pub, collected, pid, round(sim, 3), kind))
    except sqlite3.IntegrityError:
        return False
    con.execute("UPDATE articles SET dup_count=dup_count+1 WHERE id=?", (pid,))
    if press:
        con.execute("INSERT OR IGNORE INTO sources(press, domain) VALUES(?,?)", (press, domain_of(url)))
    return True

def export_csv2(con, path, day):
    cur = con.execute("""SELECT a.id,a.collected_at,a.run,a.published_at,a.press,a.reporter,a.reporter_email,a.reporter_status,a.reporter_source,
                         a.title,a.url,a.dup_count,
                         (SELECT group_concat(d.dup_url,' | ') FROM duplicates d WHERE d.primary_article_id=a.id) AS dup_urls,
                         (SELECT group_concat(d.press,' | ') FROM duplicates d WHERE d.primary_article_id=a.id) AS dup_press,
                         a.company,a.sector,a.query,a.risk_flags,a.snippet,a.ai_summary,a.ai_source,a.excluded,a.exclude_reason FROM articles a
                         WHERE substr(a.collected_at,1,10)=? ORDER BY (a.risk_flags<>'') DESC, a.id""", (day,))
    rows = cur.fetchall(); cols = [d[0] for d in cur.description]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f); w.writerow(cols); w.writerows(rows)
    return len(rows)



# ---------- 크롬 AI 검색(AI 모드) 요약 훅 ----------
# 다른 작업자가 만드는 C:\BIDGUARD\realestate_creators 의 도우미가 있을 때만 동작한다. 없으면 아무것도 하지 않는다.
# 약속(계약): 도우미 폴더에 ai_summary_cli.py 가 있으면  python ai_summary_cli.py --in 요청.json --out 결과.json  으로 부른다.
#   요청.json = [{"id":기사id,"title":..,"press":..,"url":..}, ...]  (위험어 대표 기사 최대 10건)
#   결과.json = {"stopped": false, "items":[{"id":기사id,"summary":"두 줄 요약","source":"chrome-ai-mode"}]}
#   캡차 등으로 멈추면 "stopped": true 로 돌려주고, 그날은 다시 부르지 않는다(우회 안 함).
AI_HELPER_DIR = r"C:\BIDGUARD\realestate_creators"
AI_MAX = 10

def ai_hook(base, con, arts, log, python_exe=None, timeout=900):
    import subprocess, sys
    helper_dir = os.environ.get("RE_AI_HELPER_DIR", AI_HELPER_DIR)
    cli = os.path.join(helper_dir, "ai_summary_cli.py")
    if not os.path.isfile(cli):
        return {"status": "helper-absent", "n": 0}
    stop_p = os.path.join(base, "state", "ai_stopped_day.txt")
    today = time.strftime("%Y%m%d")
    try:
        if open(stop_p).read().strip() == today: return {"status": "stopped-today", "n": 0}
    except Exception: pass
    top = [a for a in arts if a.get("risk") and a.get("id")][:AI_MAX]
    if not top: return {"status": "no-risk-articles", "n": 0}
    os.makedirs(os.path.join(base, "state"), exist_ok=True)
    rq = os.path.join(base, "state", "ai_req.json"); rs = os.path.join(base, "state", "ai_res.json")
    try: os.remove(rs)
    except Exception: pass
    with open(rq, "w", encoding="utf-8") as f:
        json.dump([{"id": a["id"], "title": a["title"], "press": a["source"], "url": a["url"]} for a in top], f, ensure_ascii=False)
    try:
        subprocess.run([python_exe or sys.executable, cli, "--in", rq, "--out", rs], cwd=helper_dir, timeout=timeout,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        res = json.load(open(rs, encoding="utf-8"))
    except Exception as e:
        return {"status": "helper-error:" + type(e).__name__, "n": 0}
    n = 0
    byid = {a["id"]: a for a in top}
    for it in res.get("items", []):
        sm = (it.get("summary") or "").strip()
        if sm and it.get("id") in byid:
            con.execute("UPDATE articles SET ai_summary=?, ai_source=? WHERE id=?", (sm[:500], it.get("source") or "chrome-ai-mode", it["id"]))
            byid[it["id"]]["ai_summary"] = sm[:500]; byid[it["id"]]["ai_source"] = it.get("source") or "chrome-ai-mode"; n += 1
    con.commit()
    if res.get("stopped"):
        open(stop_p, "w").write(today)
        return {"status": "helper-stopped(captcha etc.)", "n": n}
    return {"status": "ok", "n": n}
