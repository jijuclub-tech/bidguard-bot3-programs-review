# -*- coding: utf-8 -*-
"""규칙 기반 요약·분류(rule_based=1). AI 없이 단어 신호로만 판정하므로 빈틈이 있다(풍자·반어·맥락은 못 읽음).
유형: 광고성/홍보/정보전달/교육/학원/기사전달/사건전달   평가: 객관적/주관적/사기성/홍보성
수준: 상/중/하   댓글수준: 높음/낮음(댓글이 없거나 3개 미만이면 '판정불가')"""
import re, math

def cnt(text, words):
    t = text or ''
    return sum(t.count(w) for w in words)

AD = ['유료광고', '유료 광고', '광고 포함', '광고를 포함', '협찬', '제작지원', '제작 지원', '제공받', '원고료', '광고주', '#광고', '#ad', '파트너십', '공동구매', '내돈내산 아님']
PROMO = ['문의', '상담', '카톡', '카카오톡', '오픈채팅', 'open.kakao', 'pf.kakao', '오픈카톡', '컨설팅', '의뢰', '구독', '좋아요', '알림 설정', '멤버십', '가입', '신청', '무료 상담', '전화', '010-', '02-', '네이버 카페', 'cafe.naver', '모집', '이벤트', '방문 예약', '사무소', '홈페이지', '링크', '예약']
ACADEMY = ['학원', '수강', '개강', '수강생', '아카데미', '클래스', '캠퍼스', '스쿨', '정규반', '실전반', '강의 신청', '강의 안내', '교육생', '기수', '모집']
EDU = ['강의', '강좌', '입문', '기초', '초보', '왕초보', '가이드', '하는 법', '하는법', '방법', '배우', '공부', '원리', '노하우', '체크리스트', '총정리', '정리', '알아보', '해설', '쉽게', '권리분석', '절차']
NEWS = ['기사', '뉴스', '속보', '보도', '[단독]', '언론', '신문', '일보', '경제TV', '인용', '앵커', '리포트', '브리핑', '발표', '헤드라인', '조간', '기자']
EVENT = ['사기', '구속', '사건', '피해', '전세사기', '깡통전세', '횡령', '고소', '재판', '판결', '적발', '수사', '검찰', '경찰', '체포', '징역', '배임', '범죄', '법원', '소송', '논란', '파문', '폭로']
FRAUD_STRONG = ['확정수익', '확정 수익', '원금보장', '원금 보장', '수익보장', '수익 보장', '입금하', '입금 후', '선입금', '계좌로 입금', '투자금 입금', '리딩방 입장', '리딩방 가입', '월 천만원 보장', '대박 보장', '떡상 보장']
FRAUD_HYPE = ['무조건 오른', '무조건 수익', '무조건 돈', '100% 수익', '100%수익', '손실 없', '손해 없', '리스크 없', '반드시 오릅니다', '절대 안 떨어', '절대 손해']
FRAUD = FRAUD_STRONG + FRAUD_HYPE
NEGATE = ['않습니다', '않으며', '않습', '속지', '주의', '조심', '사칭', '원하는 분', '원하시는 분', '대상', '하지 않', '금지', '아닙니다', '없습니다']

def fraud_hits(text, words):
    """부정·경고·수강대상 안내 문맥('~하지 않습니다', '100% 수익을 원하는 분')은 사기 신호로 세지 않는다."""
    n = 0
    t = text or ''
    for w in words:
        for m in re.finditer(re.escape(w), t):
            ctx = t[max(0, m.start() - 30): m.end() + 40]
            if any(x in ctx for x in NEGATE):
                continue
            n += 1
    return n

SUBJ = ['전망', '폭락', '폭등', '망한다', '망합니다', '올라갑니다', '떨어집니다', '지금 사', '지금 팔', '무조건', '반드시', '제 생각', '개인적으로', '저는', '느낌', '예상', '같습니다', '것 같', '믿', '추천', '비추', '대세', '패닉', '버블', '쇼크', '충격', '경악', '난리']
DATA = ['통계', '실거래', '발표', '자료', '한국부동산원', 'KB', '국토부', '국토교통부', '데이터', '근거', '출처', '조사', '보고서', '법원', '등기', '공시', '지수', '%', '건수', '㎡', '평', '억원', '억 원', '한국은행', '통계청', '시행령', '개정']
CLICK = ['충격', '경악', '대폭락', '난리', '폭탄', '미쳤', '미친', '지금 안 사면', '역대급', '완전', '대박', 'ㅋㅋ', '!!', '??', '긴급', '망했', '끝났', '절대']
SPAM_C = ['http', 'www.', '텔레그램', '카톡', '오픈채팅', '수익 보장', '대출', '010', '광고', '도배', '구독 부탁', '맞구독', '재테크 문의', '리딩', '코인', '바카라', '토토']

def sentences(text):
    text = re.sub(r'\s+', ' ', text or '').strip()
    parts = re.split(r'(?<=[\.!?。！？])\s+|(?<=다\.)\s*|(?<=요\.)\s*', text)
    return [p.strip() for p in parts if p and len(p.strip()) > 8]

def clean_description(desc):
    out = []
    for ln in (desc or '').replace('\r', '').split('\n'):
        l = ln.strip()
        if not l:
            continue
        if re.match(r'^\(?\d{1,2}:\d{2}(:\d{2})?\)?[\s\-~]', l):   # 타임스탬프 목차
            continue
        if re.search(r'https?://|www\.|@\w+\.\w+|#\w+', l) and len(l) < 120:
            continue
        if cnt(l, ['문의', '카톡', '오픈채팅', '구독', '협업', '제휴', '광고 문의', '이메일', 'mail', '문의 :', '▶', '☎', '■ ', '☞']) and len(l) < 100:
            continue
        l = re.sub(r'https?://\S+', '', l)
        l = re.sub(r'#\S+', '', l).strip()
        if len(l) > 5:
            out.append(l)
    return ' '.join(out)

def make_summary(title, desc):
    c = clean_description(desc)
    ss = sentences(c)[:3]
    s = ' '.join(ss)
    if len(s) > 320:
        s = s[:317].rstrip() + '...'
    if len(s) < 20:
        return '(설명이 거의 없어 제목만 근거) ' + (title or '')
    return s

def comment_quality(comments):
    texts = [(c.get('text') or '').strip() for c in comments or []]
    texts = [t for t in texts if t]
    if len(texts) < 3:
        return '판정불가', {'n': len(texts)}
    good = spam = 0
    for t in texts:
        if cnt(t.lower(), SPAM_C) >= 1:
            spam += 1
            continue
        if len(t) >= 40 or ('?' in t and len(t) >= 15) or cnt(t, ['근거', '통계', '실거래', '세금', '대출', '금리', '권리', '입주', '공급', '질문', '궁금', '감사', '정리']) >= 1 and len(t) >= 25:
            good += 1
    n = len(texts)
    score = good / n - spam / n
    sig = {'n': n, 'good': good, 'spam': spam, 'score': round(score, 2)}
    return ('높음' if (good / n >= 0.35 and spam / n < 0.2) else '낮음'), sig

def classify(title, desc, comments=None, creator_topic='', views=None, likes=None, platform='youtube'):
    title = title or ''
    desc = desc or ''
    head = title + ' ' + desc
    sig = {}
    s_ad = cnt(head, AD)
    s_promo = cnt(desc, PROMO)
    s_acad = cnt(head, ACADEMY) + (2 if cnt(title, ['학원', '수강', '개강', '강의 모집']) else 0)
    s_edu = cnt(title, EDU) * 2 + cnt(desc, EDU) * 0.5
    s_news = cnt(title, NEWS) * 2 + cnt(desc, NEWS) * 0.5 + (1.5 if creator_topic == '부동산 뉴스' else 0)
    s_event = cnt(title, EVENT) * 2 + cnt(desc, EVENT) * 0.5
    f_strong = fraud_hits(head, FRAUD_STRONG)
    f_hype = fraud_hits(head, FRAUD_HYPE)
    s_fraud = f_strong + f_hype
    sig.update(ad=s_ad, promo=round(s_promo, 1), academy=s_acad, edu=round(s_edu, 1), news=round(s_news, 1), event=round(s_event, 1), fraud=s_fraud)
    # 유형
    if s_ad >= 1:
        typ = '광고성'
    elif s_event >= 3:
        typ = '사건전달'
    elif s_acad >= 3 and s_acad >= s_edu:
        typ = '학원'
    elif s_promo >= 6 and s_news < 3 and s_edu < 3:
        typ = '홍보'
    elif s_news >= 3 and s_news >= s_edu:
        typ = '기사전달'
    elif s_edu >= 3:
        typ = '교육'
    else:
        typ = '정보전달'
    # 평가
    subj = cnt(head, SUBJ)
    data = cnt(head, DATA)
    sig.update(subj=subj, data=data)
    if f_strong >= 1 or f_hype >= 2:
        asm = '사기성'
    elif typ in ('광고성', '홍보', '학원') or s_promo >= 8 or f_hype >= 1:
        asm = '홍보성'
    elif subj >= 3 and subj > data / 2 or cnt(title, SUBJ) >= 1 and data < 3:
        asm = '주관적'
    elif data >= 2:
        asm = '객관적'
    else:
        asm = '주관적' if subj >= 1 else '객관적'
    # 수준
    sc = 0
    L = len(clean_description(desc))
    if L >= 150:
        sc += 1
    elif L < 40 and desc.strip():
        sc -= 1      # 설명이 아예 없으면(미수집) 감점하지 않는다
    sc += 1 if data >= 4 else (0 if data >= 1 else -1)
    click = cnt(title, CLICK)
    sc -= 1 if click >= 1 else 0
    sc -= 1 if click >= 3 else 0
    sc -= 2 if s_fraud >= 1 else 0
    sc -= 1 if typ in ('광고성', '홍보') else 0
    if views and likes and views > 500 and likes / max(views, 1) > 0.02:
        sc += 1
    sig.update(quality_score=sc, desc_len=L, click=click)
    q = '상' if sc >= 2 else ('하' if sc <= -1 else '중')
    cq, csig = comment_quality(comments)
    sig['comments'] = csig
    return {'type': typ, 'assessment': asm, 'quality': q, 'comment_quality': cq,
            'summary': make_summary(title, desc), 'signals': sig}

def classify_pending(con, save_class, log=print, reviewer='rule'):
    rows = con.execute("""SELECT i.*, c.topic FROM items i JOIN creators c ON c.id=i.creator_id
                          WHERE NOT EXISTS (SELECT 1 FROM classifications x WHERE x.item_id=i.id AND x.reviewer=?)""", (reviewer,)).fetchall()
    n = 0
    for r in rows:
        cm = [dict(x) for x in con.execute('SELECT text FROM comments WHERE item_id=?', (r['id'],)).fetchall()]
        res = classify(r['title'], r['description'], cm, r['topic'], r['views'], r['likes'], r['platform'])
        save_class(con, r['id'], reviewer, True, res)
        n += 1
    con.commit()
    return n
