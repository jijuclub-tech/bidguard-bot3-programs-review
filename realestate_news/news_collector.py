# -*- coding: utf-8 -*-
"""부동산 업체·사기 뉴스 수집기 (Python 3.12 표준 라이브러리만, 무료 공개 RSS만 사용).
하루 2회(09:00 / 15:00 KST) loop.ps1 이 이 파일을 --auto 로 부른다."""
import argparse, json, os, re, sys, time, shutil, hashlib, html, math
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import newsdb

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
SLOTS = {"AM": (9, 0), "PM": (15, 0)}
SLEEP = 1.5  # 요청 사이 대기(초)
TOPICS = ["부동산 사기", "전세사기", "깡통전세", "분양사기", "기획부동산", "경매 사기"]
RISK = ["사기", "소송", "부도", "PF", "압수수색", "횡령", "배임", "고소", "고발", "기소", "구속", "불구속", "수사",
        "경찰", "검찰", "법정관리", "회생", "파산", "부실", "연체", "체불", "적발", "불법", "과징금", "제재", "먹튀",
        "깡통전세", "보증금 미반환", "미분양", "하자", "붕괴", "중대재해", "분쟁", "영업정지", "피해자", "피해자 모집"]

def now_kst(): return datetime.now(KST)
def fmt(dt): return dt.strftime("%Y-%m-%d %H:%M:%S")

def log(base, msg):
    os.makedirs(os.path.join(base, "logs"), exist_ok=True)
    line = "[%s KST] %s" % (fmt(now_kst()), msg)
    print(line, flush=True)
    try:
        with open(os.path.join(base, "logs", "run_%s.log" % now_kst().strftime("%Y%m%d")), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass

def jload(p, default):
    try:
        with open(p, encoding="utf-8") as f: return json.load(f)
    except Exception:
        return default

def jsave(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)

def norm(s): return re.sub(r"[\s\W_]+", "", s, flags=re.UNICODE).lower()

def fetch(url, stats, timeout=25):
    """429/5xx 이면 쉬었다 재시도. 성공하면 bytes, 실패하면 None."""
    for attempt, wait in enumerate((0, 20, 60)):
        if wait: time.sleep(wait)
        t0 = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            stats["ok"] += 1; stats["req_sec"] += time.time() - t0
            return data
        except urllib.error.HTTPError as e:
            stats["last_err"] = "HTTP %s" % e.code
            if e.code not in (429, 500, 502, 503, 504): break
        except Exception as e:
            stats["last_err"] = type(e).__name__ + ": " + str(e)[:80]
    stats["fail"] += 1
    return None

def gnews_url(q, hours):
    qq = "%s when:%dh" % (q, hours)
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": qq, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})

def parse_rss(data):
    items = []
    try:
        root = ET.fromstring(data)
    except Exception:
        return items
    for it in root.iter("item"):
        title = html.unescape((it.findtext("title") or "").strip())
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if source and title.endswith(" - " + source): title = title[: -len(source) - 3].strip()
        try: pub = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
        except Exception: pub = None
        if title and link: items.append({"title": title, "link": link, "source": source, "pub": pub})
    return items

def company_query(c):
    als = [c["name"]] + [a for a in c["aliases"] if a != c["name"]]
    seen = []
    for a in als:
        if a not in seen: seen.append(a)
    return "(" + " OR ".join('"%s"' % a for a in seen[:3]) + ")"

def _ex_hit(ex, t):
    """제외어가 제목에 있는지. '감독'은 '금융감독원/원' 안의 글자로는 치지 않는다."""
    e = ex.lower()
    if e == "감독":
        return re.search(r"(?<!금융)감독(?!당국|기관)", t) is not None
    return e in t or (len(norm(ex)) >= 2 and norm(ex) in norm(t))

_SCORE = re.compile(r"(?<!\d)\d{2,3}\s*[-:]\s*\d{2,3}(?!\d)")
SPORT_COMPANIES = {"신한은행", "우리은행", "하나은행", "KB국민은행", "NH농협은행", "인천도시공사", "부산도시공사", "대전도시공사", "KCC", "삼성물산", "한화 건설부문"}

def title_matches(c, title):
    t = title.lower()
    tn = norm(title)
    for ex in c.get("exclude", []):
        if _ex_hit(ex, t): return False
    # 스포츠 구단과 이름이 같은 업체: '71-64' 같은 점수 표기가 있으면 스포츠 기사로 본다
    if c["name"] in SPORT_COMPANIES and _SCORE.search(title): return False
    for a in set([c["name"]] + c["aliases"]):
        if a.lower() in t or (len(norm(a)) >= 2 and norm(a) in tn): return True
    return False

def is_nonnews(source, url, cfg):
    s = (source or "").strip().lower(); u = (url or "").lower()
    for n in cfg.get("nonnews_sources", []):
        if n.lower() == s: return n
    for dmn in cfg.get("nonnews_domains", []):
        if dmn.lower() in u: return dmn
    return ""

def risk_words(title):
    t = title
    return [w for w in RISK if (w in t if w != "PF" else re.search(r"(?<![A-Za-z])PF(?![A-Za-z])", t, re.I))]

def decide_auto(base, now):
    """지금 돌아야 하는 구간(AM/PM)을 정한다. 없으면 None."""
    st = jload(os.path.join(base, "state", "schedule.json"), {})
    today = now.strftime("%Y%m%d")
    due = []
    for slot, (h, m) in SLOTS.items():
        if now >= now.replace(hour=h, minute=m, second=0, microsecond=0) and st.get(today + "_" + slot) != "done":
            due.append(slot)
    if not due: return None, st
    slot = due[-1]
    key = today + "_" + slot
    att = st.get("attempt_" + key, {"n": 0, "t": 0})
    if att["n"] >= 3: return None, st
    if att["n"] and time.time() - att["t"] < 1800: return None, st
    return slot, st

def run(base, slot, limit, hours, copy_dir, auto_state, budget=2400):
    t_all = time.time(); start = now_kst()
    today = start.strftime("%Y%m%d")
    stages = {}
    stats = {"ok": 0, "fail": 0, "req_sec": 0.0, "last_err": ""}
    log(base, "시작 slot=%s limit=%s" % (slot, limit))
    t = time.time()
    cfg = jload(os.path.join(base, "companies.json"), {})
    comp = cfg.get("companies", [])
    if limit: comp = comp[:: max(1, len(comp) // limit)][:limit]
    seen_p = os.path.join(base, "state", "seen.json")
    seen = jload(seen_p, {"links": {}, "titles": {}})
    last = jload(os.path.join(base, "state", "last_success.json"), {})
    if not hours:
        hours = 12
        if last.get("end_epoch"):
            gap = (time.time() - last["end_epoch"]) / 3600.0
            hours = int(min(72, max(12, math.ceil(gap) + 1)))
    stages["준비"] = round(time.time() - t, 2)

    found = {}
    skipped_nonnews = []
    skipped_sports = []
    def add(items, sector, company, topic, cutoff):
        for it in items:
            if it["pub"] and it["pub"] < cutoff: continue
            nn = is_nonnews(it["source"], it["link"], cfg)
            if nn:
                skipped_nonnews.append((nn, it["source"], it["title"])); continue
            k = norm(it["title"])
            if it["link"] in seen["links"] or k in seen["titles"]: continue
            a = found.get(it["link"]) or found.get(k)
            if not a:
                a = {"title": it["title"], "link": it["link"], "source": it["source"],
                     "pub_kst": fmt(it["pub"]) if it["pub"] else "", "companies": [], "topics": [], "sectors": []}
                found[it["link"]] = a; found[k] = a
            if company and company not in a["companies"]: a["companies"].append(company)
            if sector and sector not in a["sectors"]: a["sectors"].append(sector)
            if topic and topic not in a["topics"]: a["topics"].append(topic)

    cutoff = start - timedelta(hours=hours + 1)
    t = time.time(); nreq = 0
    for i, c in enumerate(comp):
        data = fetch(gnews_url(company_query(c), hours), stats); nreq += 1
        if data:
            items = [x for x in parse_rss(data) if title_matches(c, x["title"])]
            add(items, c["sector"], c["name"], None, cutoff)
        if stats["fail"] >= 8 and stats["ok"] == 0: log(base, "연속 실패로 업체 검색 중단"); break
        time.sleep(SLEEP)
    stages["업체검색(%d개)" % len(comp)] = round(time.time() - t, 2)

    t = time.time()
    for q in TOPICS:
        data = fetch(gnews_url('"%s"' % q, hours), stats); nreq += 1
        if data: add(parse_rss(data), None, None, q, cutoff)
        time.sleep(SLEEP)
    stages["사기주제검색(%d개)" % len(TOPICS)] = round(time.time() - t, 2)
    search_fail, search_req = stats["fail"], max(1, nreq)

    t = time.time()
    cand = list({id(a): a for a in found.values()}.values())
    for a in cand:
        for c in comp:
            if c["name"] not in a["companies"] and title_matches(c, a["title"]):
                a["companies"].append(c["name"])
                if c["sector"] not in a["sectors"]: a["sectors"].append(c["sector"])
        a["risk_words"] = risk_words(a["title"])
        a["risk"] = bool(a["risk_words"]) or bool(a["topics"])
    byname = {c["name"]: c for c in comp}
    kept = []
    for a in cand:
        # 다시 붙인 업체 중 제외어에 걸리는 업체를 뺀다 (스포츠 기사 등)
        a["companies"] = [n for n in a["companies"] if n not in byname or title_matches(byname[n], a["title"])]
        if not a["companies"] and not a["topics"]:
            skipped_sports.append(a["title"]); continue
        if not a["companies"]: a["sectors"] = []
        kept.append(a)
    cand = kept
    cand.sort(key=lambda a: a["pub_kst"])  # 먼저 나온 기사가 대표(primary)가 된다
    stages["분류·위험어"] = round(time.time() - t, 2)

    # --- 원문 주소 풀기 · 기자 찾기 · 중복 판정 · DB 저장 ---
    t = time.time()
    con = newsdb.open_db(os.path.join(base, "data", "news.db"))
    collected = fmt(start); now_e = time.time()
    prims = newsdb.load_primaries(con, now_e)
    arts, dups_new, near = [], [], []
    cnt = {"resolved": 0, "resolve_fail": 0, "known_url": 0, "dup_found": 0, "rep_found": 0, "rep_total": 0, "page_fail": 0, "budget_cut": 0}
    res_fail_streak = 0
    t_enrich = time.time()
    for a in cand:
        cut = (time.time() - t_enrich) > budget
        url, st = ("", "budget") if cut else newsdb.resolve_gnews(a["link"])
        if not cut and not url and (st.startswith("http429") or st.startswith("URLError") or st.startswith("timeout")):
            time.sleep(30); url, st = newsdb.resolve_gnews(a["link"])   # 한 번만 다시 시도
        if not cut: time.sleep(SLEEP)
        if cut: cnt["budget_cut"] += 1
        if url:
            url = newsdb.clean_url(url); cnt["resolved"] += 1; res_fail_streak = 0; a["url_status"] = st
        else:
            url = a["link"]; a["url_status"] = "미해결:" + st
            if not cut:
                cnt["resolve_fail"] += 1; res_fail_streak += 1
                if res_fail_streak >= 3:
                    time.sleep(30); res_fail_streak = 0
        a["url"] = url
        nn = is_nonnews(a["source"], url, cfg)
        if nn:
            skipped_nonnews.append((nn, a["source"], a["title"])); continue
        if newsdb.url_known(con, url):
            cnt["known_url"] += 1; continue
        pid, sim, kind = newsdb.find_primary(prims, a["title"], a["pub_kst"], now_e)
        if pid is None and sim >= 0.4: near.append((round(sim, 2), a["title"]))
        # 기자(바이라인)는 원문 페이지를 한 번만 받아 확인한다 (못 찾으면 비워 두고 '미확인')
        info = {"names": [], "email": "", "how": "", "snippet": "", "status": "skip"}
        if not cut and url != a["link"]:
            info = newsdb.fetch_byline(url, a["source"]); time.sleep(SLEEP)
            if info["status"] != "ok": cnt["page_fail"] += 1
        a["reporters"] = info["names"]; a["reporter_email"] = info["email"]; a["reporter_how"] = info["how"]
        cnt["rep_total"] += 1
        if info["names"]: cnt["rep_found"] += 1
        if pid is not None:
            if newsdb.save_duplicate(con, url, a["title"], a["source"], info["names"], a["pub_kst"], collected, pid, sim, kind):
                cnt["dup_found"] += 1
                dups_new.append({"primary_id": pid, "url": url, "press": a["source"], "reporter": ", ".join(info["names"]), "similarity": round(sim, 3), "title": a["title"]})
        else:
            a["snippet"] = info["snippet"]
            if newsdb.save_article(con, a, slot, collected):
                a["id"] = con.execute("SELECT id FROM articles WHERE url=?", (url,)).fetchone()[0]
                nt = newsdb.norm_title(a["title"])
                ts = newsdb._ts(a["pub_kst"]) or now_e
                prims.append({"id": a["id"], "nt": nt, "bg": newsdb.bigrams(nt), "ts": ts})
                arts.append(a)
        con.commit()
    con.commit()
    stages["원문주소·기자·중복·DB(%d건)" % len(cand)] = round(time.time() - t, 2)
    for a in arts:
        a["dups"] = [d for d in dups_new if d["primary_id"] == a["id"]]
    ext_dups = [d for d in dups_new if d["primary_id"] not in set(a["id"] for a in arts)]
    arts.sort(key=lambda a: a["pub_kst"], reverse=True)
    rep_rate = round(100.0 * cnt["rep_found"] / cnt["rep_total"], 1) if cnt["rep_total"] else 0.0

    t = time.time()
    try: ai = newsdb.ai_hook(base, con, sorted(arts, key=lambda a: (not a["risk"], a["pub_kst"])), log=None)
    except Exception as e: ai = {"status": "hook-error:" + type(e).__name__, "n": 0}
    stages["AI요약훅(%s)" % ai["status"]] = round(time.time() - t, 2)
    t = time.time()
    ok_run = (search_fail / search_req) < 0.5
    out_dir = os.path.join(base, "out"); os.makedirs(out_dir, exist_ok=True)
    stem = "news_%s_%s" % (today, slot)
    meta = {"slot": slot, "window_hours": hours, "start_kst": fmt(start), "end_kst": "", "requests": nreq,
            "request_ok": stats["ok"], "request_fail": stats["fail"], "last_error": stats["last_err"],
            "companies_searched": len(comp), "candidates": len(cand), "new_articles": len(arts),
            "duplicates_found": cnt["dup_found"], "skipped_nonnews": len(skipped_nonnews), "skipped_sports_or_excluded": len(skipped_sports), "known_url_skipped": cnt["known_url"],
            "reporter_found": cnt["rep_found"], "reporter_checked": cnt["rep_total"], "reporter_found_rate_pct": rep_rate,
            "url_resolved": cnt["resolved"], "url_resolve_fail": cnt["resolve_fail"], "page_fail": cnt["page_fail"], "budget_cut": cnt["budget_cut"],
            "risk_articles": sum(1 for a in arts if a["risk"]), "stage_seconds": stages, "total_seconds": 0}
    paths = [os.path.join(out_dir, stem + ".json"), os.path.join(out_dir, stem + ".md")]
    n = 1
    while os.path.exists(paths[0]):
        n += 1; paths = [os.path.join(out_dir, "%s_%d.%s" % (stem, n, e)) for e in ("json", "md")]
    csv_path = os.path.join(out_dir, "news_db_%s.csv" % today)
    def write_all(copy):
        end = now_kst(); meta["end_kst"] = fmt(end); meta["total_seconds"] = round(time.time() - t_all, 2)
        jsave(paths[0], {"meta": meta, "articles": [{k: v for k, v in a.items() if k != "risk"} | {"risk": a["risk"]} for a in arts], "duplicates_of_older": ext_dups})
        with open(paths[1], "w", encoding="utf-8") as f: f.write(make_md(meta, arts, ext_dups))
        newsdb.export_csv2(con, csv_path, start.strftime("%Y-%m-%d"))
        if copy:
            os.makedirs(copy_dir, exist_ok=True)
            for p in paths + [csv_path]: shutil.copy2(p, copy_dir)
    write_all(False)
    stages["저장·CSV"] = round(time.time() - t, 2)
    if copy_dir:
        t = time.time()
        try:
            write_all(True); stages["복사"] = round(time.time() - t, 2)
        except Exception as e:
            log(base, "복사 실패: %s" % e)
    write_all(bool(copy_dir) and os.path.isdir(copy_dir))
    con.close()

    if ok_run:
        cutt = time.time() - 30 * 86400
        for a in cand:
            seen["links"][a["link"]] = time.time(); seen["titles"][norm(a["title"])] = time.time()
        seen["links"] = {k: v for k, v in seen["links"].items() if v > cutt}
        seen["titles"] = {k: v for k, v in seen["titles"].items() if v > cutt}
        jsave(seen_p, seen)
        jsave(os.path.join(base, "state", "last_success.json"), {"end_epoch": time.time(), "end_kst": meta["end_kst"], "slot": slot})
    if skipped_nonnews or skipped_sports:
        log(base, "제외: 비뉴스 %d건 %s / 스포츠·제외어 %d건 %s" % (len(skipped_nonnews), json.dumps([x[2][:30] for x in skipped_nonnews][:10], ensure_ascii=False),
            len(skipped_sports), json.dumps([x[:30] for x in skipped_sports][:10], ensure_ascii=False)))
    if near: log(base, "유사도 0.4~0.6(중복 아님 판정): " + json.dumps(sorted(near, reverse=True)[:15], ensure_ascii=False))
    log(base, "끝 slot=%s 후보=%d 새기사=%d 중복=%d 기자확인=%d/%d(%.1f%%) 위험=%d 요청 %d(실패 %d) 총 %.1f초 단계=%s ok=%s" % (
        slot, len(cand), len(arts), cnt["dup_found"], cnt["rep_found"], cnt["rep_total"], rep_rate, meta["risk_articles"], nreq, stats["fail"],
        meta["total_seconds"], json.dumps(stages, ensure_ascii=False), ok_run))
    return ok_run, meta, paths

def art_line(a, flag=True):
    who = a["reporters"] and (", ".join(a["reporters"]) + (" <%s>" % a["reporter_email"] if a.get("reporter_email") else "")) or "기자 미확인"
    s = "%s[%s](%s) — %s · %s · %s" % ("⚠ " if (a["risk"] and flag) else "", a["title"], a["url"], a["source"], who, a["pub_kst"][5:16])
    if a.get("ai_summary"): s += "\n    - AI 요약(%s): %s" % (a.get("ai_source", ""), a["ai_summary"].replace("\n", " "))
    return s

def dup_lines(a, indent):
    out = []
    if a.get("dups"):
        out.append("%s- 같은 기사 %d건:" % (indent, len(a["dups"])))
        for d in a["dups"]:
            out.append("%s  - [%s](%s) · %s · %s (유사도 %.2f)" % (indent, d["press"] or "언론사 미상", d["url"], d["reporter"] or "기자 미확인", d["title"][:40], d["similarity"]))
    return out

def make_md(meta, arts, ext_dups=()):
    L = ["# 부동산 업체 뉴스 (%s) — %s" % (meta["slot"], meta["start_kst"][:10]), "",
         "- 시작 %s KST / 끝 %s KST / 총 %s초 (검색 범위 최근 %d시간)" % (meta["start_kst"], meta["end_kst"], meta["total_seconds"], meta["window_hours"]),
         "- 단계별 초: " + ", ".join("%s %s" % (k, v) for k, v in meta["stage_seconds"].items()),
         "- 업체 %d곳 검색, 요청 %d회(실패 %d), 후보 %d건 → 새 대표 기사 %d건, 중복 %d건, 위험어·사기 주제 %d건" % (
             meta["companies_searched"], meta["requests"], meta["request_fail"], meta["candidates"], meta["new_articles"], meta["duplicates_found"], meta["risk_articles"]),
         "- 기자 확인율 %s%% (%d/%d)" % (meta["reporter_found_rate_pct"], meta["reporter_found"], meta["reporter_checked"]), ""]
    risk = [a for a in arts if a["risk"]]
    L.append("## ⚠ 위험어 포함 기사 (%d건)" % len(risk)); L.append("")
    for a in risk:
        L.append("- " + art_line(a, False))
        L.append("  - 대상: %s · 위험어: %s" % (", ".join(a["companies"]) or ("주제: " + ", ".join(a["topics"])), ", ".join(a["risk_words"]) or "사기 주제"))
        L += dup_lines(a, "  ")
    L.append("")
    by = {}
    for a in arts:
        if not a["companies"]: continue
        c0 = a["companies"][0]; s0 = a["sectors"][0] if a["sectors"] else "기타"
        by.setdefault(s0, {}).setdefault(c0, []).append(a)
    L.append("## 분야별 업체 기사"); L.append("")
    for s in sorted(by):
        L.append("### %s" % s)
        for c in sorted(by[s]):
            L.append("- **%s**" % c)
            for a in by[s][c]:
                extra = (" (함께 언급: %s)" % ", ".join(a["companies"][1:])) if len(a["companies"]) > 1 else ""
                L.append("  - " + art_line(a) + extra)
                L += dup_lines(a, "    ")
        L.append("")
    gen = [a for a in arts if not a["companies"]]
    L.append("## 업체 미지정 사기·주제 기사 (%d건)" % len(gen)); L.append("")
    for a in gen:
        L.append("- " + art_line(a) + " · 주제: " + ", ".join(a["topics"]))
        L += dup_lines(a, "  ")
    if ext_dups:
        L.append(""); L.append("## 이전에 저장된 기사에 붙은 중복 (%d건)" % len(ext_dups)); L.append("")
        for d in ext_dups:
            L.append("- 대표 기사 id %s ← [%s](%s) · %s (유사도 %.2f)" % (d["primary_id"], d["press"] or "언론사 미상", d["url"], d["reporter"] or "기자 미확인", d["similarity"]))
    return "\n".join(L) + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--auto", action="store_true"); ap.add_argument("--slot", choices=["AM", "PM"])
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--hours", type=int, default=0)
    ap.add_argument("--data-dir", default=HERE)
    ap.add_argument("--copy-dir", default=r"C:\Users\<USER>\BIDGUARD_news_out")
    a = ap.parse_args()
    base = a.data_dir
    lock = os.path.join(base, "state", "run.lock"); os.makedirs(os.path.dirname(lock), exist_ok=True)
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 7200:
        print("이미 실행 중(lock)"); return 0
    slot = a.slot; now = now_kst(); st = None
    if a.auto:
        slot, st = decide_auto(base, now)
        if not slot: return 0
    elif not slot:
        slot = "AM" if now.hour < 12 else "PM"
    try:
        with open(lock, "w") as f: f.write("%d %s" % (os.getpid(), fmt(now)))
        ok, meta, paths = run(base, slot, a.limit, a.hours, a.copy_dir, st)
        if a.auto:
            st = jload(os.path.join(base, "state", "schedule.json"), {})
            key = now.strftime("%Y%m%d") + "_" + slot
            if ok:
                for s in SLOTS:  # 더 이른 구간은 이 실행이 덮었다고 본다
                    if SLOTS[s] <= SLOTS[slot]: st[now.strftime("%Y%m%d") + "_" + s] = "done"
            else:
                att = st.get("attempt_" + key, {"n": 0, "t": 0}); att["n"] += 1; att["t"] = time.time(); st["attempt_" + key] = att
            keep = (now - timedelta(days=10)).strftime("%Y%m%d")
            st = {k: v for k, v in st.items() if k[:8] >= keep or k.startswith("attempt_") and k[8:16] >= keep}
            jsave(os.path.join(base, "state", "schedule.json"), st)
    finally:
        try: os.remove(lock)
        except Exception: pass
    return 0

if __name__ == "__main__":
    sys.exit(main())
