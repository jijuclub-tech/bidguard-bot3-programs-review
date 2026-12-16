# -*- coding: utf-8 -*-
"""Chrome(전용 프로필) + CDP(표준 라이브러리 웹소켓)로 Google 검색 AI 모드(udm=50)에 물어 요약·분류를 받는다.
- 사용자 기본 프로필은 쓰지 않고 chrome_profile 폴더를 따로 쓴다. 디버그 포트는 127.0.0.1 만.
- 캡차·'비정상 트래픽'·로그인 벽·AI 모드 미제공이 보이면 그날 AI를 멈추고 화면을 저장한다. 풀거나 우회하지 않는다."""
import os, re, json, time, socket, base64, struct, subprocess, random, urllib.request, urllib.parse
from rc_common import *

class AIBlocked(Exception):
    pass

# ---------- 최소 웹소켓 클라이언트 ----------
class WS:
    def __init__(self, url, timeout=30):
        u = urllib.parse.urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout)
        self.sock.settimeout(timeout)
        self.buf = b''
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + ('?' + u.query if u.query else '')
        req = ('GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n'
               'Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n') % (path, u.hostname, u.port, key)
        self.sock.sendall(req.encode())
        while b'\r\n\r\n' not in self.buf:
            d = self.sock.recv(4096)
            if not d:
                raise IOError('웹소켓 핸드셰이크 실패')
            self.buf += d
        head, self.buf = self.buf.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n')[0] + b' ':
            raise IOError('웹소켓 거부: ' + head[:80].decode('latin1'))

    def _read(self, n):
        while len(self.buf) < n:
            d = self.sock.recv(65536)
            if not d:
                raise IOError('웹소켓 연결 끊김')
            self.buf += d
        r, self.buf = self.buf[:n], self.buf[n:]
        return r

    def send(self, text):
        data = text.encode('utf-8')
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126); hdr += struct.pack('>H', n)
        else:
            hdr.append(0x80 | 127); hdr += struct.pack('>Q', n)
        mask = os.urandom(4)
        hdr += mask
        self.sock.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b''
        while True:
            b1, b2 = self._read(2)
            fin, op = b1 & 0x80, b1 & 0x0f
            n = b2 & 0x7f
            if n == 126:
                n = struct.unpack('>H', self._read(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._read(8))[0]
            payload = self._read(n)
            if op == 8:
                raise IOError('웹소켓 닫힘')
            if op == 9:   # ping -> pong
                self.sock.sendall(bytes([0x8A, 0x80 | len(payload)]) + b'\x00\x00\x00\x00' + payload) if len(payload) < 126 else None
                continue
            if op in (1, 0, 2):
                msg += payload
                if fin:
                    return msg.decode('utf-8', 'replace')

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass

class CDP:
    def __init__(self, ws_url):
        self.ws = WS(ws_url)
        self.i = 0
    def call(self, method, params=None, timeout=60):
        self.i += 1
        mid = self.i
        self.ws.send(json.dumps({'id': mid, 'method': method, 'params': params or {}}))
        end = time.time() + timeout
        self.ws.sock.settimeout(timeout)
        while time.time() < end:
            m = json.loads(self.ws.recv())
            if m.get('id') == mid:
                if 'error' in m:
                    raise RuntimeError('%s: %s' % (method, m['error']))
                return m.get('result', {})
        raise TimeoutError(method)
    def eval(self, expr):
        r = self.call('Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return (r.get('result') or {}).get('value')

def find_chrome(cfg):
    if cfg.get('chrome_path') and os.path.exists(cfg['chrome_path']):
        return cfg['chrome_path']
    for p in [r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
              os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'), '/usr/bin/google-chrome']:
        if os.path.exists(p):
            return p
    return None

class ChromeAI:
    def __init__(self, cfg, headless=False):
        self.cfg = cfg
        self.proc = None
        self.cdp = None
        self.headless = headless
        self.port = int(cfg['chrome_port'])

    def start(self):
        exe = find_chrome(self.cfg)
        if not exe:
            raise AIBlocked('Chrome 실행 파일을 찾지 못함')
        prof = self.cfg['chrome_profile']
        os.makedirs(prof, exist_ok=True)
        args = [exe, '--user-data-dir=' + prof, '--remote-debugging-port=%d' % self.port, '--remote-debugging-address=127.0.0.1',
                '--remote-allow-origins=http://127.0.0.1:%d' % self.port, '--no-first-run', '--no-default-browser-check',
                '--lang=ko-KR', '--window-size=1100,900', '--disable-features=Translate', 'about:blank']
        if self.headless:
            args.insert(1, '--headless=new')
            args.insert(1, '--no-sandbox')
        else:
            args += ['--window-position=-32000,-32000']      # 화면 밖에 띄움(최소화 대용)
        flags = 0x08000000 if IS_WIN else 0                   # CREATE_NO_WINDOW
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        end = time.time() + 40
        while time.time() < end:
            try:
                tabs = json.load(urllib.request.urlopen('http://127.0.0.1:%d/json/list' % self.port, timeout=3))
                pages = [t for t in tabs if t.get('type') == 'page']
                if pages:
                    self.cdp = CDP(pages[0]['webSocketDebuggerUrl'])
                    self.cdp.call('Page.enable'); self.cdp.call('Runtime.enable')
                    return
            except Exception:
                time.sleep(1)
        raise AIBlocked('Chrome 디버그 포트 연결 실패')

    def stop(self):
        try:
            if self.cdp:
                self.cdp.call('Browser.close', timeout=5)
        except Exception:
            pass
        try:
            if self.cdp:
                self.cdp.ws.close()
        except Exception:
            pass
        if self.proc:
            try:
                self.proc.wait(timeout=8)
            except Exception:
                self.proc.terminate()

    def screenshot(self, name):
        try:
            r = self.cdp.call('Page.captureScreenshot', {'format': 'png'})
            os.makedirs(os.path.join(BASE, 'shots'), exist_ok=True)
            p = os.path.join(BASE, 'shots', '%s_%s.png' % (name, now_kst().strftime('%Y%m%d_%H%M%S')))
            with open(p, 'wb') as f:
                f.write(base64.b64decode(r['data']))
            return p
        except Exception as e:
            return None

    BLOCK_TXT = ['unusual traffic', '비정상적인 트래픽', '자동화된 쿼리', 'not a robot', '로봇이 아닙니다', 'captcha', 'CAPTCHA', 'detected unusual']
    UNAVAIL_TXT = ['AI 모드를 사용할 수 없', 'AI Mode is not available', 'AI 모드는 아직', 'not available in your']

    def ask(self, prompt, max_wait=100):
        """AI 모드에 질문하고 (답변 전체 텍스트, 최종 URL)을 돌려준다. 차단·로그인 벽이면 AIBlocked."""
        url = 'https://www.google.com/search?udm=50&hl=ko&q=' + urllib.parse.quote(prompt)
        self.cdp.call('Page.navigate', {'url': url})
        end = time.time() + max_wait
        last, stable = '', 0
        time.sleep(4)
        while time.time() < end:
            cur = self.cdp.eval('location.href') or ''
            txt = self.cdp.eval('document.body ? document.body.innerText : ""') or ''
            if '/sorry/' in cur or any(b in txt for b in self.BLOCK_TXT):
                shot = self.screenshot('ai_block')
                raise AIBlocked('차단/캡차 화면 감지 (%s) 화면=%s' % (cur[:80], shot))
            if 'accounts.google.com' in cur or 'ServiceLogin' in cur:
                shot = self.screenshot('ai_signin')
                raise AIBlocked('로그인 벽 (%s) 화면=%s' % (cur[:80], shot))
            if any(b in txt for b in self.UNAVAIL_TXT):
                shot = self.screenshot('ai_unavail')
                raise AIBlocked('AI 모드 미제공 화면 화면=%s' % shot)
            if 'udm=50' not in cur and 'google.com/search' in cur:
                # AI 모드가 아닌 일반 검색으로 돌려보냄 = 이 계정/지역에서 AI 모드 미제공
                shot = self.screenshot('ai_redirected')
                raise AIBlocked('AI 모드로 열리지 않고 일반 검색으로 이동 (%s) 화면=%s' % (cur[:100], shot))
            if txt == last and len(txt) > 300:
                stable += 1
            else:
                stable = 0
            last = txt
            if stable >= 3:        # 약 9초 동안 글이 안 변하면 답이 끝난 것으로 본다
                return txt, cur
            time.sleep(3)
        if len(last) > 300:
            return last, ''
        shot = self.screenshot('ai_timeout')
        raise AIBlocked('답변 시간 초과 화면=%s' % shot)

# ---------- 프롬프트·파싱 ----------
TYPES = ['광고성', '홍보', '정보전달', '교육', '학원', '기사전달', '사건전달']
ASMS = ['객관적', '주관적', '사기성', '홍보성']
QS = ['상', '중', '하']
CQS = ['높음', '낮음']

def build_prompt(item, comments):
    """프롬프트는 짧게: 너무 길면 입력창에서 뒤쪽 지시가 잘려 AI가 형식을 못 본다(04:34 시험)."""
    t = (item['title'] or '')[:50]
    d = re.sub(r'\s+', ' ', re.sub(r'https?://\S+', '', item['description'] or ''))[:80]
    cm = ' / '.join(re.sub(r'\s+', ' ', c)[:30] for c in comments[:2])
    p = ('부동산 영상/글 평가. 제목:%s 설명:%s 댓글:%s || '
         '반드시 아래 5줄을 각각 한 줄씩 써줘. '
         '요약=(내용 2~3문장) 유형=(광고성/홍보/정보전달/교육/학원/기사전달/사건전달 중 하나) '
         '평가=(객관적/주관적/사기성/홍보성 중 하나) 수준=(상/중/하 중 하나) 댓글수준=(높음/낮음 중 하나)') % (t, d, cm)
    return p

def _last(txt, key, allowed):
    best = None
    for m in re.finditer(key + r'\s*[=:：]\s*\**\s*([^\n,，/]{1,12})', txt):
        v = m.group(1).strip().strip('*()（）[] ').strip()
        for a in allowed:
            if v.startswith(a):
                best = a
    return best

def answer_region(txt):
    """페이지 글에서 AI 답만 잘라낸다. 답은 프롬프트 에코 뒤, 'AI 대답에는 오류가' 앞에 온다."""
    end = txt.find('AI 대답에는 오류가')
    body = txt[:end] if end > 0 else txt
    k = body.rfind('에 대한 AI 모드 대답')
    if k < 0:
        return body
    return body[k + len('에 대한 AI 모드 대답'):]

def parse_answer(txt):
    reg = answer_region(txt)
    r = {'type': _last(reg, '유형', TYPES), 'assessment': _last(reg, '평가', ASMS),
         'quality': _last(reg, '(?<!댓글)수준', QS), 'comment_quality': _last(reg, '댓글수준', CQS)}
    m = re.search(r'요약\s*[=:：]\s*(.+?)(?=\n\s*유형\s*[=:：]|$)', reg, re.S)
    summ = None
    if m:
        summ = re.sub(r'\[강조 표시 (시작|끝)\]', '', m.group(1))
        summ = re.sub(r'\s+', ' ', summ).strip().strip('()（） ').strip()
    if not summ:
        lines = [l.strip() for l in reg.split('\n') if len(l.strip()) >= 30 and not re.match(r'(유형|평가|수준|댓글수준)\s*[=:：]', l.strip())]
        summ = lines[0] if lines else None
    r['summary'] = summ[:500] if summ else None
    ok = all(r[k] for k in ('type', 'assessment', 'quality'))
    return r, ok
