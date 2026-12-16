# -*- coding: utf-8 -*-
"""기존 DB 행을 지우지 않고 스포츠·제외어·비뉴스 기사에 excluded=1 표시만 한다."""
import json, os, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import newsdb, news_collector as nc
base = os.path.dirname(os.path.abspath(__file__))
cfg = json.load(open(os.path.join(base, "companies.json"), encoding="utf-8"))
by = {c["name"]: c for c in cfg["companies"]}
con = newsdb.open_db(os.path.join(base, "data", "news.db"))
cnt = {"articles": 0, "dups": 0}
for id_, title, press, url, comp, query in con.execute("SELECT id,title,press,url,company,query FROM articles").fetchall():
    comps = [x.strip() for x in (comp or "").split(",") if x.strip()]
    keep = [n for n in comps if n not in by or nc.title_matches(by[n], title)]
    nn = nc.is_nonnews(press, url, cfg)
    reason = ("비뉴스:" + nn) if nn else ("스포츠/제외어" if comps and not keep and not (query or "") else "")
    if reason:
        con.execute("UPDATE articles SET excluded=1, exclude_reason=? WHERE id=?", (reason, id_)); cnt["articles"] += 1
for id_, title, press, url, pid in con.execute("SELECT id,dup_title,press,dup_url,primary_article_id FROM duplicates").fetchall():
    row = con.execute("SELECT company,query,excluded FROM articles WHERE id=?", (pid,)).fetchone() or ("", "", 0)
    comps = [x.strip() for x in (row[0] or "").split(",") if x.strip()]
    keep = [n for n in comps if n not in by or nc.title_matches(by[n], title or "")]
    nn = nc.is_nonnews(press, url, cfg)
    if nn or row[2] or (comps and not keep and not (row[1] or "")): cnt["dups"] += 1
con.commit()
print(json.dumps(cnt), con.execute("SELECT excluded,exclude_reason,count(*) FROM articles GROUP BY 1,2").fetchall(), con.execute("SELECT count(*) FROM articles").fetchone())
