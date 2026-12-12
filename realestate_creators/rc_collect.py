# -*- coding: utf-8 -*-
"""수집: 유튜브(Invidious 공개 API: 채널 최신 영상·영상 상세·인기 댓글), 네이버 블로그 RSS.
유료 YouTube Data API·API 키 사용 없음. 요청 사이 1~2초 대기. 로그인·차단 우회 없음.
참고: youtube.com/feeds/videos.xml(RSS)은 robots.txt 에서 크롤러에 Disallow 로 되어 있어 쓰지 않고 Invidious 로 대신한다."""
import re, html, json, datetime, urllib.parse
import xml.etree.ElementTree as ET
from rc_common import *
from rc_db import *

SRC_YT = 'invidious:yt.chocolatemoo53.com'
SRC_NB = 'naver_rss:rss.blog.naver.com'

def kst_from_epoch(e):
    try:
        return datetime.datetime.fromtimestamp(int(e), KST).strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        return None

def strip_html(s):
    s = re.sub(r'<br\s*/?>', '\n', s or '', flags=re.I)
    s = re.sub(r'</p>', '\n', s, flags=re.I)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s)
    return re.sub(r'[ \t\u00a0]+', ' ', s).strip()

def watch_page_detail(vid, cfg):
    """Invidious /videos 가 서버 오류일 때의 대체: 공개 시청 페이지 HTML 의 og:title·shortDescription·viewCount 만 읽는다(로그인 없음)."""
    st, body = http_get('https://www.youtube.com/watch?v=' + vid, cfg, tries=2)
    if st != 200 or not body:
        return {}
    s = body.decode('utf-8', 'replace')
    out = {}
    m = re.search(r'<meta property="og:title" content="([^"]*)"', s)
    if m:
        out['title'] = html.unescape(m.group(1))
    m = re.search(r'"shortDescription":"((?:[^"\\]|\\.)*)"', s)
    if m:
        try:
            out['description'] = json.loads('"' + m.group(1) + '"')
        except Exception:
            pass
    m = re.search(r'"viewCount":"(\d+)"', s)
    if m:
        out['viewCount'] = int(m.group(1))
    out['_via'] = 'youtube_watch_html'
    return out

def collect_youtube(con, cfg, cr, first_run, stats):
    B = cfg['invidious']
    j = http_json('%s/channels/%s/latest?hl=ko' % (B, cr['channel_id']), cfg)
    vids = (j or {}).get('videos') if isinstance(j, dict) else None
    if not vids:
        stats['errors'].append('latest 실패 %s' % cr['name'])
        return
    limit = cfg['first_run_per_creator'] if first_run else cfg['daily_per_creator']
    n_new = 0
    for v in vids:
        if n_new >= limit:
            break
        vid = v['videoId']
        exists = con.execute('SELECT id FROM items WHERE item_key=?', ('yt:' + vid,)).fetchone()
        if exists:
            continue
        if con.execute('SELECT 1 FROM duplicates WHERE dup_url=?', ('https://www.youtube.com/watch?v=' + vid,)).fetchone():
            continue
        # 상세(좋아요 수 등)는 서버가 가끔 500 이므로 실패해도 최신 목록 값으로 계속한다
        d = http_json('%s/videos/%s?hl=ko' % (B, vid), cfg, tries=1, backoff=1) or {}
        via = SRC_YT
        if not d.get('description') and not d.get('title'):
            d = watch_page_detail(vid, cfg)
            via = SRC_YT + '+youtube_watch_html(상세 대체)' if d else SRC_YT
        cm = http_json('%s/comments/%s?sort_by=top&hl=ko' % (B, vid), cfg, tries=2, backoff=1) or {}
        comments = []
        for c in (cm.get('comments') or [])[:cfg['comments_per_item']]:
            comments.append({'id': c.get('commentId'), 'author': c.get('author'), 'text': (c.get('content') or '').strip(),
                             'likes': c.get('likeCount'), 'published_text': c.get('publishedText')})
        it = {
            'creator_id': cr['id'], 'platform': 'youtube', 'item_key': 'yt:' + vid,
            'url': 'https://www.youtube.com/watch?v=' + vid,
            'title': d.get('title') or v.get('title'),
            'published_at': kst_from_epoch(d.get('published') or v.get('published')),
            'views': d.get('viewCount') or v.get('viewCount'), 'likes': (d.get('likeCount') or None),
            'comment_count': cm.get('commentCount'),
            'description': (d.get('description') or v.get('description') or '').strip(),
            'source': via, 'author': cr['name'],
        }
        res, iid = add_item(con, it, comments)
        con.commit()
        stats[res] = stats.get(res, 0) + 1
        if res in ('new', 'dup'):
            n_new += 1
        if res == 'new':
            stats['new_item_ids'].append(iid)

def parse_rfc822(s):
    try:
        from email.utils import parsedate_to_datetime
        return parsedate_to_datetime(s).astimezone(KST).strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        return None

def collect_naver(con, cfg, cr, first_run, stats):
    st, body = http_get('https://rss.blog.naver.com/%s.xml' % cr['blog_id'], cfg)
    if st != 200 or not body:
        stats['errors'].append('RSS 실패 %s (%s)' % (cr['name'], st))
        return
    try:
        ch = ET.fromstring(body).find('channel')
        items = ch.findall('item')
    except Exception as e:
        stats['errors'].append('RSS 파싱 실패 %s' % cr['name'])
        return
    limit = cfg['first_run_per_creator'] if first_run else cfg['daily_per_creator']
    n_new = 0
    for e in items:
        if n_new >= limit:
            break
        link = (e.findtext('link') or '').strip().split('?')[0]
        m = re.search(r'/(\d{6,})$', link)
        key = 'nb:%s:%s' % (cr['blog_id'], m.group(1) if m else link)
        if con.execute('SELECT id FROM items WHERE item_key=?', (key,)).fetchone():
            continue
        if con.execute('SELECT 1 FROM duplicates WHERE dup_url=?', (link,)).fetchone():
            continue
        desc = strip_html(e.findtext('description'))
        it = {'creator_id': cr['id'], 'platform': 'naver_blog', 'item_key': key, 'url': link,
              'title': (e.findtext('title') or '').strip(), 'published_at': parse_rfc822(e.findtext('pubDate')),
              'views': None, 'likes': None, 'comment_count': None, 'description': desc,
              'source': SRC_NB, 'author': (e.findtext('author') or cr['name'])}
        res, iid = add_item(con, it, [])
        con.commit()
        stats[res] = stats.get(res, 0) + 1
        if res in ('new', 'dup'):
            n_new += 1
        if res == 'new':
            stats['new_item_ids'].append(iid)

def collect_all(con, cfg, stats, only=None, max_creators=None):
    rows = con.execute('SELECT * FROM creators WHERE active=1 ORDER BY id').fetchall()
    if only:
        rows = [r for r in rows if r['platform'] == only]
    if max_creators:
        rows = rows[:max_creators]
    for cr in rows:
        first_run = con.execute('SELECT COUNT(*) FROM items WHERE creator_id=?', (cr['id'],)).fetchone()[0] == 0
        try:
            if cr['platform'] == 'youtube':
                collect_youtube(con, cfg, cr, first_run, stats)
            else:
                collect_naver(con, cfg, cr, first_run, stats)
        except Exception as e:
            stats['errors'].append('%s: %s' % (cr['name'], str(e)[:100]))
            log('수집 오류 %s %s' % (cr['name'], e), 'WARN')
    return stats
