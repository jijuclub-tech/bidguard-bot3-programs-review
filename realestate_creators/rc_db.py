# -*- coding: utf-8 -*-
import sqlite3, os, json, hashlib, re
from rc_common import now_kst, BASE

SCHEMA = """
CREATE TABLE IF NOT EXISTS creators(
  id INTEGER PRIMARY KEY, platform TEXT NOT NULL, name TEXT, url TEXT UNIQUE NOT NULL,
  channel_id TEXT, blog_id TEXT, subscribers INTEGER, topic TEXT, active INTEGER DEFAULT 1,
  verified_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, creator_id INTEGER NOT NULL REFERENCES creators(id),
  platform TEXT, item_key TEXT UNIQUE NOT NULL, url TEXT UNIQUE NOT NULL, title TEXT,
  published_at TEXT, views INTEGER, likes INTEGER, comment_count INTEGER, description TEXT,
  content_hash TEXT, source TEXT NOT NULL, author TEXT, collected_at TEXT NOT NULL, updated_at TEXT);
CREATE INDEX IF NOT EXISTS ix_items_hash ON items(content_hash);
CREATE TABLE IF NOT EXISTS comments(
  id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id), comment_id TEXT,
  author TEXT, text TEXT, likes INTEGER, published_text TEXT, collected_at TEXT,
  UNIQUE(item_id, comment_id));
CREATE TABLE IF NOT EXISTS classifications(
  id INTEGER PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(id),
  reviewer TEXT NOT NULL,            -- rule | bot | chrome_ai
  rule_based INTEGER NOT NULL,       -- 1=규칙 기반
  type TEXT, assessment TEXT, quality TEXT, comment_quality TEXT,
  summary TEXT, signals TEXT, prompt TEXT, raw_answer TEXT, created_at TEXT NOT NULL,
  UNIQUE(item_id, reviewer));
CREATE TABLE IF NOT EXISTS duplicates(
  id INTEGER PRIMARY KEY, dup_url TEXT UNIQUE NOT NULL, dup_title TEXT, creator_id INTEGER,
  published_at TEXT, original_item_id INTEGER NOT NULL REFERENCES items(id),
  reason TEXT, source TEXT, detected_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY, started_at TEXT, finished_at TEXT, stats TEXT, notes TEXT);
"""

def connect(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con

def kst_str():
    return now_kst().strftime('%Y-%m-%d %H:%M:%S')

def norm_text(s):
    s = re.sub(r'https?://\S+', ' ', s or '')
    s = re.sub(r'[^0-9A-Za-z가-힣]+', '', s).lower()
    return s

def content_hash(creator_id, title, desc):
    """같은 제목 + 같은 설명(앞 300자)이면 같은 내용(재업로드·전재). 채널 공통 안내문만 같은 다른 영상은 중복이 아니다."""
    d = norm_text(desc)
    if len(d) >= 60:
        base = 'TD:' + norm_text(title) + ':' + d[:300]
    else:
        base = 'T:%s:%s' % (creator_id, norm_text(title))   # 설명이 짧으면 같은 제작자의 같은 제목만
    return hashlib.sha1(base.encode('utf-8')).hexdigest()

def upsert_creator(con, c):
    row = con.execute('SELECT id FROM creators WHERE url=?', (c['url'],)).fetchone()
    if row:
        con.execute('UPDATE creators SET name=?, subscribers=COALESCE(?,subscribers), topic=?, verified_at=? WHERE id=?',
                    (c['name'], c.get('subscribers'), c['topic'], kst_str(), row['id']))
        return row['id']
    cur = con.execute('INSERT INTO creators(platform,name,url,channel_id,blog_id,subscribers,topic,verified_at,note) VALUES(?,?,?,?,?,?,?,?,?)',
                      (c['platform'], c['name'], c['url'], c.get('channel_id'), c.get('blog_id'), c.get('subscribers'), c['topic'], kst_str(), c.get('note', '')))
    return cur.lastrowid

def add_item(con, it, comments):
    """-> ('new'|'updated'|'dup', item_id). 같은 내용이 이미 있으면 duplicates 에만 기록하고 본문·댓글은 저장하지 않는다."""
    now = kst_str()
    ex = con.execute('SELECT id FROM items WHERE item_key=?', (it['item_key'],)).fetchone()
    if ex:
        con.execute('UPDATE items SET views=?, likes=COALESCE(?,likes), comment_count=COALESCE(?,comment_count), updated_at=? WHERE id=?',
                    (it.get('views'), it.get('likes'), it.get('comment_count'), now, ex['id']))
        return 'updated', ex['id']
    if con.execute('SELECT 1 FROM duplicates WHERE dup_url=?', (it['url'],)).fetchone():
        return 'dup', None
    h = content_hash(it['creator_id'], it['title'], it.get('description'))
    orig = con.execute('SELECT id FROM items WHERE content_hash=? ORDER BY id LIMIT 1', (h,)).fetchone()
    if orig:
        con.execute('INSERT INTO duplicates(dup_url,dup_title,creator_id,published_at,original_item_id,reason,source,detected_at) VALUES(?,?,?,?,?,?,?,?)',
                    (it['url'], it['title'], it['creator_id'], it.get('published_at'), orig['id'], 'content_hash 동일(내용 미저장)', it['source'], now))
        return 'dup', orig['id']
    cur = con.execute('INSERT INTO items(creator_id,platform,item_key,url,title,published_at,views,likes,comment_count,description,content_hash,source,author,collected_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                      (it['creator_id'], it['platform'], it['item_key'], it['url'], it['title'], it.get('published_at'), it.get('views'), it.get('likes'), it.get('comment_count'), it.get('description'), h, it['source'], it.get('author'), now, now))
    iid = cur.lastrowid
    for c in comments or []:
        con.execute('INSERT OR IGNORE INTO comments(item_id,comment_id,author,text,likes,published_text,collected_at) VALUES(?,?,?,?,?,?,?)',
                    (iid, c.get('id'), c.get('author'), c.get('text'), c.get('likes'), c.get('published_text'), now))
    return 'new', iid

def save_class(con, item_id, reviewer, rule_based, r):
    con.execute("""INSERT INTO classifications(item_id,reviewer,rule_based,type,assessment,quality,comment_quality,summary,signals,prompt,raw_answer,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(item_id,reviewer) DO UPDATE SET rule_based=excluded.rule_based,type=excluded.type,assessment=excluded.assessment,
                   quality=excluded.quality,comment_quality=excluded.comment_quality,summary=excluded.summary,signals=excluded.signals,
                   prompt=excluded.prompt,raw_answer=excluded.raw_answer,created_at=excluded.created_at""",
                (item_id, reviewer, 1 if rule_based else 0, r.get('type'), r.get('assessment'), r.get('quality'), r.get('comment_quality'),
                 r.get('summary'), json.dumps(r.get('signals'), ensure_ascii=False) if r.get('signals') is not None else None,
                 r.get('prompt'), r.get('raw_answer'), kst_str()))
