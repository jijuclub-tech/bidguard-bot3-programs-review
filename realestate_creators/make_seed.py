# -*- coding: utf-8 -*-
# 시드 생성기(박스에서 1회 실행): verify_channels.json(실측) + 검색에서 확인한 채널 -> creators_seed.json
import json, time, urllib.request, os
V=json.load(open(os.path.join(os.path.dirname(__file__),'..','verify_channels.json'),encoding='utf-8'))
byname={}
for c in V:
    if c.get('channel_id'): byname[c['ranking_name']]=c
def pick(prefix):
    for k,c in byname.items():
        if k.startswith(prefix): return c
    raise SystemExit('missing '+prefix)
# (이름 접두어, 주제)
RANK=[("월급쟁이부자들TV","투자·종합"),("부읽남TV","투자·종합"),("아파트설명서TV","투자·종합"),("재테크읽어주는 파일럿","투자·종합"),("단희TV","투자·종합"),("표영호 tv","투자·종합"),("아영이네 행복주택","투자·종합"),("쇼킹부동산","투자·종합"),("라이트하우스","투자·종합"),("모두의부동산","투자·종합"),("놀라운부동산","투자·종합"),("아파트써처","투자·종합"),("박병찬의 부자병법","투자·종합"),("[이현철] 아파트사이클연구소","투자·종합"),("젠틀홍의 부동산TV","투자·종합"),("이주임의 회사 몰래하는 부동산","투자·종합"),("대단한 부동산 꼰대들","투자·종합"),("부동산과학자","투자·종합"),("부동산쇼","투자·종합"),("위험한 부동산","투자·종합"),("유근용의 투자공부","투자·종합"),("이승훈 부동산 연구소","투자·종합"),
("머니인사이드","부동산 뉴스"),("집코노미","부동산 뉴스"),("땅집고","부동산 뉴스"),("복덕방기자들","부동산 뉴스"),("채부심","부동산 뉴스"),("김종갑의 경제부동산","부동산 뉴스"),
("부동산경매꾼","경매·공매"),("한국경매","경매·공매"),
("미분양 줍줍TV","청약·분양"),("재개발은 진와이스","재개발·재건축")]
EXTRA=[("UCUnaClgXxrWztGlWlUwU__w","경매·공매"),("UCNj4VVVJSLVARaQg_rp38zw","경매·공매"),("UCcl46r1PLtVh9oOKmV7fEKw","경매·공매"),
("UCmxl-lSUa5uzignAkbZnoww","부동산 학원·강사"),("UCAVN506ZNIBlcuUYZSwMQvQ","부동산 학원·강사"),("UCb87NkXetRJwph6H4pVilrA","부동산 학원·강사"),
("UCMagiOuXSFpyFfozFm30ocw","청약·분양"),("UC-9wK49qHlUp-ic41xoyCfQ","청약·분양"),("UCU-sDFa8ZckKQuYBgcox4Fw","청약·분양")]
out=[]
for pre,topic in RANK:
    c=pick(pre)
    out.append(dict(platform='youtube',name=c['name'],url='https://www.youtube.com/channel/'+c['channel_id'],channel_id=c['channel_id'],blog_id=None,subscribers=c.get('sub'),topic=topic,note=''))
B='https://yt.chocolatemoo53.com/api/v1'
for cid,topic in EXTRA:
    j=json.load(urllib.request.urlopen(urllib.request.Request(f"{B}/channels/{cid}",headers={'User-Agent':'Mozilla/5.0'}),timeout=30))
    out.append(dict(platform='youtube',name=j['author'],url='https://www.youtube.com/channel/'+j['authorId'],channel_id=j['authorId'],blog_id=None,subscribers=j.get('subCount'),topic=topic,note=''))
    time.sleep(1.5)
BL=[("jkedu2023","경매·공매"),("jkedu2022","부동산 학원·강사"),("se040217","경매·공매"),("sukgc","부동산 학원·강사"),("navsong06","투자·종합"),("yeonem","경매·공매"),("burglar4","경매·공매"),("auction_hyun","경매·공매"),("newcity9114","청약·분양"),("wnlrosid","청약·분양"),("zzoneok2","재개발·재건축"),("hh_s_bb","투자·종합"),("herbj1004","투자·종합"),("skmkn81","투자·종합"),("ihappy0304","투자·종합"),("sonnynam","부동산 뉴스"),("top-reviewer","부동산 뉴스"),("hs-980-0080","부동산 뉴스"),("kkumbitrealty","투자·종합"),("wolfhan7","부동산 학원·강사")]
import xml.etree.ElementTree as ET
for b,topic in BL:
    raw=urllib.request.urlopen(urllib.request.Request(f"https://rss.blog.naver.com/{b}.xml",headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read()
    ch=ET.fromstring(raw).find('channel')
    nm=ch.findtext('title')
    out.append(dict(platform='naver_blog',name=nm,url='https://blog.naver.com/'+b,channel_id=None,blog_id=b,subscribers=None,topic=topic,note='RSS 확인'))
    time.sleep(1.2)
json.dump(out,open(os.path.join(os.path.dirname(__file__),'creators_seed.json'),'w',encoding='utf-8'),ensure_ascii=False,indent=1)
print(len(out), sum(1 for o in out if o['platform']=='youtube'), sum(1 for o in out if o['platform']!='youtube'))
