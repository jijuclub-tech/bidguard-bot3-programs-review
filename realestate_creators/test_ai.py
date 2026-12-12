# -*- coding: utf-8 -*-
# Chrome AI 모드 시험(항목 N개). 사용: python test_ai.py [개수] [--headless]
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import *
from rc_db import *
from rc_chrome_ai import *
cfg = load_config()
n = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 3
headless = '--headless' in sys.argv
if '--port' in sys.argv: cfg['chrome_port'] = int(sys.argv[sys.argv.index('--port') + 1])
if '--profile' in sys.argv: cfg['chrome_profile'] = sys.argv[sys.argv.index('--profile') + 1]
con = connect(cfg['db_path'])
rows = con.execute("SELECT * FROM items WHERE length(description)>100 ORDER BY id LIMIT ?", (n,)).fetchall()
ai = ChromeAI(cfg, headless=headless)
t0 = time.time(); print(ts(), 'chrome start'); ai.start(); print('started %.1fs' % (time.time() - t0))
try:
    for it in rows:
        cm = [r['text'] for r in con.execute('SELECT text FROM comments WHERE item_id=? LIMIT 3', (it['id'],))]
        p = build_prompt(it, cm)
        t1 = time.time(); st = ts()
        try:
            txt, cur = ai.ask(p)
        except AIBlocked as e:
            print(st, 'BLOCKED:', e); break
        res, ok = parse_answer(txt)
        print(st, '%.1fs' % (time.time() - t1), 'parsed=', ok, json.dumps(res, ensure_ascii=False)[:600])
        print('--- raw tail ---'); print(txt[-900:]); print('=== url', cur[:100])
        time.sleep(25)
finally:
    ai.stop()
