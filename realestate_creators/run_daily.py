# -*- coding: utf-8 -*-
"""하루 1회(11:00 KST) 실행: 시드 -> 수집 -> 규칙 분류 -> Chrome AI(최대 40건) -> 내보내기. 단계별 시각·소요시간을 KST로 기록."""
import os, sys, json, time, random, argparse, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import *
from rc_db import *
from rc_collect import collect_all
from rc_classify import classify_pending
from rc_export import export_daily

LOCK = os.path.join(BASE, 'run.lock')

def pid_alive(pid):
    try:
        if IS_WIN:
            out = os.popen('tasklist /FI "PID eq %d" /NH' % pid).read()
            return str(pid) in out
        os.kill(pid, 0)
        return True
    except Exception:
        return False

def take_lock():
    if os.path.exists(LOCK):
        try:
            d = json.load(open(LOCK))
            if pid_alive(d.get('pid', 0)) and time.time() - d.get('t', 0) < 4 * 3600:
                return False
        except Exception:
            pass
    json.dump({'pid': os.getpid(), 't': time.time(), 'started': ts()}, open(LOCK, 'w'))
    return True

def release_lock():
    try:
        os.remove(LOCK)
    except Exception:
        pass

class Timer:
    def __init__(self):
        self.stages = []
    def stage(self, name):
        return _Stage(self, name)

class _Stage:
    def __init__(self, t, name):
        self.t, self.name = t, name
    def __enter__(self):
        self.s = time.time(); self.st = ts()
        log('단계 시작: %s' % self.name)
    def __exit__(self, *a):
        sec = time.time() - self.s
        self.t.stages.append({'stage': self.name, 'start_kst': self.st, 'end_kst': ts(), 'seconds': round(sec, 1)})
        log('단계 끝: %s (%.1f초)' % (self.name, sec))

def run_ai(con, cfg, stats, limit):
    from rc_chrome_ai import ChromeAI, AIBlocked, build_prompt, parse_answer
    ids = [r['id'] for r in con.execute("""SELECT i.id FROM items i WHERE NOT EXISTS (SELECT 1 FROM classifications x WHERE x.item_id=i.id AND x.reviewer='chrome_ai')
                                          ORDER BY (i.published_at IS NULL), i.published_at DESC""").fetchall()][:limit]
    stats['ai'] = {'asked': 0, 'ok': 0, 'parse_fail': 0, 'blocked': None, 'per_item': []}
    if not ids:
        return
    ai = ChromeAI(cfg, headless=cfg.get('chrome_headless', False))
    try:
        ai.start()
        for n, iid in enumerate(ids):
            it = con.execute('SELECT * FROM items WHERE id=?', (iid,)).fetchone()
            cm = [r['text'] for r in con.execute('SELECT text FROM comments WHERE item_id=? ORDER BY likes DESC LIMIT 3', (iid,)).fetchall()]
            prompt = build_prompt(it, cm)
            t0 = time.time(); st = ts()
            try:
                txt, cur = ai.ask(prompt)
            except AIBlocked as e:
                stats['ai']['blocked'] = str(e)
                log('AI 중단(오늘은 규칙 기반만 사용): %s' % e, 'WARN')
                break
            stats['ai']['asked'] += 1
            res, ok = parse_answer(txt)
            res['prompt'] = prompt
            res['raw_answer'] = txt[:6000]
            res['signals'] = {'final_url': cur}
            sec = round(time.time() - t0, 1)
            if ok:
                if not res.get('summary'):
                    r0 = con.execute("SELECT summary FROM classifications WHERE item_id=? AND reviewer='rule'", (iid,)).fetchone()
                    res['summary'] = r0['summary'] if r0 else None
                if not res.get('comment_quality'):
                    res['comment_quality'] = '판정불가'
                save_class(con, iid, 'chrome_ai', False, res)
                stats['ai']['ok'] += 1
            else:
                stats['ai']['parse_fail'] += 1
                save_class(con, iid, 'chrome_ai_raw', False, res)   # 파싱 실패 원문은 따로 보관(표시에는 쓰지 않음)
            con.commit()
            stats['ai']['per_item'].append({'item_id': iid, 'start_kst': st, 'seconds': sec, 'parsed': ok})
            if n < len(ids) - 1:
                time.sleep(random.uniform(cfg['ai_gap_min'], cfg['ai_gap_max']))
    except AIBlocked as e:
        stats['ai']['blocked'] = str(e)
        log('AI 시작 실패: %s' % e, 'WARN')
    finally:
        ai.stop()

def main():
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--ai-limit', type=int, default=None)
    ap.add_argument('--no-ai', action='store_true')
    ap.add_argument('--only', choices=['youtube', 'naver_blog'])
    ap.add_argument('--max-creators', type=int)
    ap.add_argument('--config')
    a = ap.parse_args()
    cfg = load_config()
    if not take_lock():
        log('이미 실행 중(run.lock) - 종료', 'WARN')
        return 3
    tm = Timer()
    stats = {'new': 0, 'dup': 0, 'updated': 0, 'errors': [], 'new_item_ids': []}
    started = ts()
    con = connect(cfg['db_path'])
    try:
        with tm.stage('시드(제작자 등록)'):
            seed = json.load(open(os.path.join(BASE, 'creators_seed.json'), encoding='utf-8'))
            for c in seed:
                upsert_creator(con, c)
            con.commit()
        with tm.stage('수집'):
            collect_all(con, cfg, stats, only=a.only, max_creators=a.max_creators)
        with tm.stage('규칙 기반 분류'):
            stats['rule_classified'] = classify_pending(con, save_class, log)
        ai_hours = cfg.get('ai_hours', [11, 13])
        in_slot = ai_hours[0] <= now_kst().hour < ai_hours[1]
        if cfg.get('ai_enabled') and not a.no_ai and (in_slot or a.ai_limit is not None):
            with tm.stage('Chrome AI 모드 요약·분류'):
                run_ai(con, cfg, stats, a.ai_limit if a.ai_limit is not None else cfg['ai_max_per_day'])
        with tm.stage('내보내기'):
            cp, mp, cnts = export_daily(con, cfg, stats)
            stats['export'] = [cp, mp]
            stats['counts'] = cnts
    except Exception:
        stats['errors'].append(traceback.format_exc()[-400:])
        log(traceback.format_exc(), 'ERROR')
    finally:
        stats['stages'] = tm.stages
        stats.pop('new_item_ids', None)
        con.execute('INSERT INTO runs(started_at,finished_at,stats,notes) VALUES(?,?,?,?)', (started, ts(), json.dumps(stats, ensure_ascii=False), ''))
        con.commit()
        con.close()
        release_lock()
    with open(os.path.join(BASE, 'data', 'last_run.json'), 'w', encoding='utf-8') as f:
        json.dump({'date': now_kst().strftime('%Y-%m-%d'), 'started': started, 'finished': ts(), 'stats': stats}, f, ensure_ascii=False, indent=1)
    log('완료: 신규 %s 중복 %s 오류 %d' % (stats['new'], stats['dup'], len(stats['errors'])))
    return 0

if __name__ == '__main__':
    sys.exit(main())
