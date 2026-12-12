# -*- coding: utf-8 -*-
import os, csv, collections
from rc_common import *

def best_class(con, item_id):
    """표시용 분류: chrome_ai > bot > rule 순서로 있는 것을 쓴다."""
    for rv in ('chrome_ai', 'bot', 'rule'):
        r = con.execute('SELECT * FROM classifications WHERE item_id=? AND reviewer=?', (item_id, rv)).fetchone()
        if r and r['type']:
            return r
    return None

def export_daily(con, cfg, stats=None):
    out = cfg['out_dir']
    os.makedirs(out, exist_ok=True)
    day = now_kst().strftime('%Y%m%d')
    rows = con.execute("""SELECT i.*, c.name AS cname, c.topic, c.platform AS cplat FROM items i JOIN creators c ON c.id=i.creator_id
                          ORDER BY i.published_at DESC""").fetchall()
    cp = os.path.join(out, 'creators_%s.csv' % day)
    cnts = {k: collections.Counter() for k in ('type', 'assessment', 'quality', 'comment_quality')}
    data = []
    with open(cp, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['제작자', '플랫폼', '주제', '제목', '링크', '게시일(KST)', '조회수', '좋아요', '댓글수', '출처', '요약', '유형', '평가', '수준', '댓글수준', '분류자', '규칙기반', '수집시각(KST)'])
        for r in rows:
            c = best_class(con, r['id'])
            if c:
                for k in cnts:
                    cnts[k][c[k]] += 1
            w.writerow([r['cname'], r['cplat'], r['topic'], r['title'], r['url'], r['published_at'], r['views'], r['likes'], r['comment_count'], r['source'],
                        c['summary'] if c else '', c['type'] if c else '', c['assessment'] if c else '', c['quality'] if c else '', c['comment_quality'] if c else '',
                        c['reviewer'] if c else '', c['rule_based'] if c else '', r['collected_at']])
            data.append((r, c))
    ndup = con.execute('SELECT COUNT(*) FROM duplicates').fetchone()[0]
    mp = os.path.join(out, 'creators_%s.md' % day)
    with open(mp, 'w', encoding='utf-8') as f:
        f.write('# 부동산 유튜버·블로거 콘텐츠 일일 정리 (%s, KST)\n\n' % now_kst().strftime('%Y-%m-%d %H:%M'))
        f.write('- 제작자 %d명 / 수집 항목 %d건 / 중복(내용 미저장) %d건\n' % (con.execute('SELECT COUNT(*) FROM creators').fetchone()[0], len(rows), ndup))
        if stats:
            f.write('- 이번 실행: 신규 %s, 중복 %s, 오류 %d건\n' % (stats.get('new', 0), stats.get('dup', 0), len(stats.get('errors', []))))
        f.write('- 분류는 chrome_ai > bot(수동 검토) > 규칙기반 순서로 표시. 규칙기반은 빈틈이 있으니 참고용.\n\n')
        for k, label in (('type', '유형'), ('assessment', '평가'), ('quality', '수준'), ('comment_quality', '댓글수준')):
            f.write('## %s별\n' % label)
            for v, n in cnts[k].most_common():
                f.write('- %s: %d\n' % (v, n))
            f.write('\n')
        f.write('## 최근 항목 (최대 60건)\n\n')
        for r, c in data[:60]:
            f.write('### [%s](%s)\n' % ((r['title'] or '')[:80].replace('[', '(').replace(']', ')'), r['url']))
            f.write('- 제작자: %s (%s·%s) / 게시 %s / 조회 %s / 출처 %s\n' % (r['cname'], r['cplat'], r['topic'], r['published_at'], r['views'], r['source']))
            if c:
                f.write('- 분류(%s%s): 유형 %s · 평가 %s · 수준 %s · 댓글수준 %s\n' % (c['reviewer'], ', 규칙기반' if c['rule_based'] else '', c['type'], c['assessment'], c['quality'], c['comment_quality']))
                f.write('- 요약: %s\n\n' % (c['summary'] or ''))
    return cp, mp, {k: dict(v) for k, v in cnts.items()}
