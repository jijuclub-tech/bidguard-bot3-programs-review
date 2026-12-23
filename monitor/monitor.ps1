# BIDGUARD 상태 모니터 (tvpc-samsung) - 작은 항상 위 창 + 트레이 아이콘
# 노래방 / 부동산 뉴스 / 유튜버·블로거 상태를 30초마다 읽기 전용으로 확인한다. 다른 프로그램 파일은 수정하지 않는다.
$ErrorActionPreference = 'Continue'
$monDir = 'C:\BIDGUARD\monitor'
New-Item -ItemType Directory -Force -Path $monDir | Out-Null
$logF = Join-Path $monDir 'monitor.log'
function MLog($m) { try { Add-Content -Path $logF -Value ((Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $m) -Encoding UTF8 } catch {} }

$created = $false
$mutex = New-Object System.Threading.Mutex($true, 'Local\BIDGUARD_StatusMonitor', [ref]$created)
if (-not $created) { MLog '이미 실행 중 - 종료'; exit 0 }
MLog ('모니터 시작 PID ' + $PID + ' 세션 ' + [System.Diagnostics.Process]::GetCurrentProcess().SessionId)

$cs = @'
using System;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Diagnostics;
using System.Management;
using System.Runtime.InteropServices;

namespace BgMon {
  public class Prog {
    public string Name, Base, Detail = "", Last = "-", Next = "-", State = "missing", OutDir = "";
  }

  public class MonitorForm : Form {
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
    const int WM_MOUSEACTIVATE = 0x0021, MA_NOACTIVATE = 3, WM_NCLBUTTONDOWN = 0xA1, HTCAPTION = 2;

    public static string MonDir = @"C:\BIDGUARD\monitor";
    static TimeZoneInfo Kst = TimeZoneInfo.FindSystemTimeZoneById("Korea Standard Time");
    List<Prog> progs = new List<Prog>();
    Timer timer = new Timer();
    NotifyIcon tray = new NotifyIcon();
    ContextMenuStrip menu = new ContextMenuStrip();
    bool collapsed = false;
    Point downPos; bool moved = false; bool down = false;
    string posFile;
    Font fTitle, fName, fSmall;
    DateTime lastCheck = DateTime.MinValue;
    int W = 290, H = 116, B = 40;
    int trayColorKey = -1;
    DateTime lastErrLog = DateTime.MinValue;
    string lastErrMsg = "";

    public MonitorForm() {
      posFile = Path.Combine(MonDir, "pos.txt");
      FormBorderStyle = FormBorderStyle.None;
      ShowInTaskbar = false;
      TopMost = true;
      StartPosition = FormStartPosition.Manual;
      Opacity = 0.88;
      BackColor = Color.FromArgb(28, 30, 36);
      DoubleBuffered = true;
      Size = new Size(W, H);
      fTitle = new Font("맑은 고딕", 8.5f, FontStyle.Bold);
      fName = new Font("맑은 고딕", 8.5f, FontStyle.Bold);
      fSmall = new Font("맑은 고딕", 8f);

      Prog k = new Prog(); k.Name = "노래방"; k.Base = @"C:\BIDGUARD\karaoke"; k.OutDir = @"C:\BIDGUARD\karaoke\out";
      Prog n = new Prog(); n.Name = "부동산 뉴스"; n.Base = @"C:\BIDGUARD\realestate_news"; n.OutDir = @"C:\BIDGUARD\realestate_news\out";
      Prog c = new Prog(); c.Name = "유튜버·블로거"; c.Base = @"C:\BIDGUARD\realestate_creators"; c.OutDir = @"C:\BIDGUARD\realestate_creators\out";
      progs.Add(k); progs.Add(n); progs.Add(c);

      BuildMenu();
      tray.Icon = MakeIcon(Color.Gray);
      tray.Text = "BIDGUARD 상태";
      tray.Visible = true;
      tray.ContextMenuStrip = menu;
      tray.MouseClick += delegate(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) ToggleVisible(); };
      ContextMenuStrip = menu;

      MouseDown += OnDown; MouseMove += OnMove; MouseUp += OnUp;

      PlaceDefault();
      LoadPos();
      timer.Interval = 30000;
      timer.Tick += delegate { Refresh_(); };
      timer.Start();
      Refresh_();
    }

    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams {
      get {
        CreateParams cp = base.CreateParams;
        cp.ExStyle |= 0x08000000; // WS_EX_NOACTIVATE
        cp.ExStyle |= 0x00000080; // WS_EX_TOOLWINDOW (작업표시줄·AltTab 에 안 보임)
        return cp;
      }
    }
    protected override void WndProc(ref Message m) {
      if (m.Msg == WM_MOUSEACTIVATE) { m.Result = (IntPtr)MA_NOACTIVATE; return; }
      base.WndProc(ref m);
    }
    protected override void OnPaint(PaintEventArgs e) {
      base.OnPaint(e);
      Graphics g = e.Graphics;
      g.SmoothingMode = SmoothingMode.AntiAlias;
      g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;
      if (collapsed) {
        Color oc = Overall();
        using (SolidBrush b = new SolidBrush(oc)) g.FillEllipse(b, 5, 5, B - 10, B - 10);
        using (Font f = new Font("맑은 고딕", 9f, FontStyle.Bold))
        using (SolidBrush tb = new SolidBrush(Color.White)) {
          StringFormat sf = new StringFormat(); sf.Alignment = StringAlignment.Center; sf.LineAlignment = StringAlignment.Center;
          g.DrawString("B", f, tb, new RectangleF(5, 5, B - 10, B - 10), sf);
        }
        using (Pen p = new Pen(Color.FromArgb(90, 255, 255, 255))) g.DrawEllipse(p, 2, 2, B - 4, B - 4);
        return;
      }
      using (Pen p = new Pen(Color.FromArgb(80, 255, 255, 255))) g.DrawRectangle(p, 0, 0, Width - 1, Height - 1);
      using (SolidBrush tb = new SolidBrush(Color.FromArgb(230, 235, 245)))
        g.DrawString("BIDGUARD 작업 상태", fTitle, tb, 8, 4);
      using (SolidBrush sb = new SolidBrush(Color.FromArgb(150, 160, 175))) {
        string t = lastCheck == DateTime.MinValue ? "" : lastCheck.ToString("HH:mm") + " 확인";
        SizeF sz = g.MeasureString(t, fSmall);
        g.DrawString(t, fSmall, sb, Width - sz.Width - 6, 5);
      }
      int y = 24;
      foreach (Prog p in progs) {
        Color c = StateColor(p.State);
        using (SolidBrush b = new SolidBrush(c)) g.FillEllipse(b, 9, y + 5, 11, 11);
        using (SolidBrush nb = new SolidBrush(Color.White))
          g.DrawString(p.Name, fName, nb, 25, y + 1);
        using (SolidBrush db = new SolidBrush(p.State == "error" ? Color.FromArgb(255, 140, 140) : Color.FromArgb(200, 205, 215)))
          g.DrawString(p.Detail, fSmall, db, new RectangleF(104, y + 2, Width - 108, 18));
        using (SolidBrush lb = new SolidBrush(Color.FromArgb(160, 170, 185)))
          g.DrawString("마지막 " + p.Last + "   다음 " + p.Next, fSmall, lb, 25, y + 17);
        y += 30;
      }
    }

    static Color StateColor(string s) {
      if (s == "running") return Color.FromArgb(60, 200, 90);
      if (s == "error") return Color.FromArgb(230, 60, 60);
      if (s == "missing") return Color.FromArgb(110, 110, 120);
      return Color.FromArgb(170, 170, 180);
    }
    Color Overall() {
      bool anyRun = false, anyErr = false;
      foreach (Prog p in progs) { if (p.State == "error") anyErr = true; if (p.State == "running") anyRun = true; }
      if (anyErr) return StateColor("error");
      if (anyRun) return StateColor("running");
      return StateColor("idle");
    }

    void BuildMenu() {
      ToolStripMenuItem open = new ToolStripMenuItem("열기");
      foreach (Prog p in progs) {
        Prog pp = p;
        ToolStripMenuItem it = new ToolStripMenuItem(p.Name + " 결과 폴더");
        it.Click += delegate { OpenFolder(pp); };
        open.DropDownItems.Add(it);
      }
      menu.Items.Add(open);
      ToolStripMenuItem ref_ = new ToolStripMenuItem("지금 새로 확인");
      ref_.Click += delegate { Refresh_(); };
      menu.Items.Add(ref_);
      ToolStripMenuItem col = new ToolStripMenuItem("접기/펼치기");
      col.Click += delegate { ToggleCollapse(); };
      menu.Items.Add(col);
      ToolStripMenuItem hide = new ToolStripMenuItem("숨기기 (트레이 아이콘으로 다시 표시)");
      hide.Click += delegate { Hide(); };
      menu.Items.Add(hide);
      menu.Items.Add(new ToolStripSeparator());
      ToolStripMenuItem close = new ToolStripMenuItem("닫기");
      close.Click += delegate { tray.Visible = false; Application.Exit(); };
      menu.Items.Add(close);
    }
    void OpenFolder(Prog p) {
      try {
        string d = Directory.Exists(p.OutDir) ? p.OutDir : (Directory.Exists(p.Base) ? p.Base : @"C:\BIDGUARD");
        Process.Start("explorer.exe", "\"" + d + "\"");
      } catch {}
    }
    void ToggleVisible() {
      if (Visible) Hide(); else { Show(); KeepTop(); }
    }

    void OnDown(object s, MouseEventArgs e) { if (e.Button == MouseButtons.Left) { down = true; moved = false; downPos = e.Location; } }
    void OnMove(object s, MouseEventArgs e) {
      if (down && !moved && (Math.Abs(e.X - downPos.X) > 4 || Math.Abs(e.Y - downPos.Y) > 4)) {
        moved = true;
        ReleaseCapture();
        SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, IntPtr.Zero);
      }
    }
    void OnUp(object s, MouseEventArgs e) {
      if (e.Button != MouseButtons.Left) return;
      if (down && !moved) ToggleCollapse();
      down = false;
      SavePos();
    }
    void ToggleCollapse() {
      Rectangle wa = Screen.FromControl(this).WorkingArea;
      int right = Right, bottom = Bottom;
      collapsed = !collapsed;
      if (collapsed) {
        Size = new Size(B, B);
        using (GraphicsPath gp = new GraphicsPath()) { gp.AddEllipse(0, 0, B, B); Region = new Region(gp); }
      } else {
        Region = null;
        Size = new Size(W, H);
      }
      // 오른쪽 아래 모서리 유지
      int x = right - Width, y = bottom - Height;
      if (x < wa.Left) x = wa.Left; if (y < wa.Top) y = wa.Top;
      if (x + Width > wa.Right) x = wa.Right - Width; if (y + Height > wa.Bottom) y = wa.Bottom - Height;
      Location = new Point(x, y);
      Invalidate();
      SavePos();
    }

    void PlaceDefault() {
      Rectangle wa = Screen.PrimaryScreen.WorkingArea;
      Location = new Point(wa.Right - W - 12, wa.Bottom - H - 12);
    }
    void LoadPos() {
      try {
        if (!File.Exists(posFile)) return;
        string[] a = File.ReadAllText(posFile).Trim().Split(',');
        if (a.Length < 2) return;
        int x = int.Parse(a[0]), y = int.Parse(a[1]);
        Rectangle vs = SystemInformation.VirtualScreen;
        if (x >= vs.Left - 5 && y >= vs.Top - 5 && x < vs.Right - 20 && y < vs.Bottom - 20) Location = new Point(x, y);
      } catch {}
    }
    void SavePos() { try { File.WriteAllText(posFile, Left + "," + Top); } catch {} }
    void KeepTop() { try { SetWindowPos(Handle, (IntPtr)(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010); } catch {} }

    // ---------- 상태 읽기 (읽기 전용) ----------
    static DateTime NowKst() { return TimeZoneInfo.ConvertTimeFromUtc(DateTime.UtcNow, Kst); }
    static string ReadText(string p) {
      try {
        using (FileStream fs = new FileStream(p, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
        using (StreamReader sr = new StreamReader(fs, Encoding.UTF8, true)) return sr.ReadToEnd();
      } catch { return null; }
    }
    static string TailLine(string p) {
      string t = ReadText(p); if (t == null) return null;
      string[] L = t.Replace("\r", "").Split('\n');
      for (int i = L.Length - 1; i >= 0; i--) if (L[i].Trim().Length > 0) return L[i].Trim();
      return "";
    }
    static string[] TailLines(string p, int n) {
      string t = ReadText(p); if (t == null) return new string[0];
      string[] L = t.Replace("\r", "").Split('\n');
      List<string> r = new List<string>();
      for (int i = L.Length - 1; i >= 0 && r.Count < n; i--) if (L[i].Trim().Length > 0) r.Add(L[i].Trim());
      r.Reverse(); return r.ToArray();
    }
    static string JStr(string json, string key) {
      if (json == null) return null;
      Match m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"");
      if (m.Success) return m.Groups[1].Value;
      m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*([-0-9.]+|true|false|null)");
      return m.Success ? m.Groups[1].Value : null;
    }
    static string FmtT(DateTime t, DateTime now) {
      if (t.Date == now.Date) return t.ToString("HH:mm");
      if (t.Date == now.Date.AddDays(-1)) return "어제 " + t.ToString("HH:mm");
      if (t.Date == now.Date.AddDays(1)) return "내일 " + t.ToString("HH:mm");
      return t.ToString("MM/dd HH:mm");
    }
    static bool TryParseKst(string s, out DateTime t) {
      t = DateTime.MinValue;
      if (string.IsNullOrEmpty(s)) return false;
      s = s.Trim().Replace('T', ' ');
      if (s.Length > 19) s = s.Substring(0, 19);
      string[] fmts = { "yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd HH:mm", "yyyyMMdd HH:mm:ss" };
      return DateTime.TryParseExact(s, fmts, System.Globalization.CultureInfo.InvariantCulture, System.Globalization.DateTimeStyles.None, out t);
    }
    static string NextOf(DateTime now, int[] hours) {
      foreach (int h in hours) { DateTime c = now.Date.AddHours(h); if (c > now) return FmtT(c, now); }
      return FmtT(now.Date.AddDays(1).AddHours(hours[0]), now);
    }
    static string HM(DateTime t) { return t.ToString("MM-dd HH:mm"); }

    // 프로세스 명령줄 (한 번 모아서 사용)
    static List<string> CmdLines() {
      List<string> r = new List<string>();
      try {
        using (ManagementObjectSearcher s = new ManagementObjectSearcher("SELECT CommandLine FROM Win32_Process WHERE Name='powershell.exe' OR Name='python.exe' OR Name='pwsh.exe' OR Name='pythonw.exe'"))
        foreach (ManagementObject o in s.Get()) { object c = o["CommandLine"]; if (c != null) r.Add(c.ToString()); }
      } catch {}
      return r;
    }
    static bool AnyCmd(List<string> cmds, string pattern) {
      foreach (string c in cmds) if (Regex.IsMatch(c, pattern, RegexOptions.IgnoreCase)) return true;
      return false;
    }
    static bool LockAlive(string lockPath) {
      try {
        if (!File.Exists(lockPath)) return false;
        string t = ReadText(lockPath); if (t == null) return false;
        Match m = Regex.Match(t, "\\d+"); if (!m.Success) return false;
        int pid = int.Parse(m.Value);
        try { Process p = Process.GetProcessById(pid); return !p.HasExited; } catch { return false; }
      } catch { return false; }
    }
    static string Latest(string dir, string pattern) {
      try {
        if (!Directory.Exists(dir)) return null;
        FileInfo best = null;
        foreach (FileInfo f in new DirectoryInfo(dir).GetFiles(pattern)) if (best == null || f.LastWriteTime > best.LastWriteTime) best = f;
        return best == null ? null : best.FullName;
      } catch { return null; }
    }
    static bool Recent(string path, double minutes) {
      try { return File.Exists(path) && (DateTime.Now - File.GetLastWriteTime(path)).TotalMinutes < minutes; } catch { return false; }
    }

    void CheckKaraoke(Prog p, List<string> cmds, DateTime now) {
      string b = p.Base;
      if (!Directory.Exists(b)) { p.State = "missing"; p.Detail = "설치 전(없음)"; p.Last = "-"; p.Next = "03:00"; return; }
      string day = now.ToString("yyyyMMdd");
      bool loop = AnyCmd(cmds, "kara_loop\\.ps1") || LockAlive(Path.Combine(b, @"state\loop.lock"));
      bool collecting = AnyCmd(cmds, "kara_daily_pc\\.py");
      bool linking = AnyCmd(cmds, "kara_linkcheck_pc\\.py");
      bool done = File.Exists(Path.Combine(b, @"logs\done_" + day + ".flag"));
      bool ldone = File.Exists(Path.Combine(b, @"logs\linkdone_" + day + ".flag"));

      // 마지막 실행
      string lastLog = Latest(Path.Combine(b, "logs"), "karaoke_*.log");
      if (lastLog != null) {
        DateTime lw = File.GetLastWriteTime(lastLog);
        p.Last = FmtT(lw, now) + (Path.GetFileName(lastLog).Contains("_test") ? "" : "");
      } else p.Last = "-";
      // status.json 우선
      string sj = Path.Combine(b, @"state\status.json");
      string js = File.Exists(sj) ? ReadText(sj) : null;

      if (collecting) { p.State = "running"; p.Detail = "수집 중"; }
      else if (linking) { p.State = "running"; p.Detail = "링크 점검 중"; }
      else if (!loop) { p.State = "error"; p.Detail = "루프 꺼짐"; }
      else if (done && ldone) { p.State = "idle"; p.Detail = "오늘 완료"; }
      else if (done) { p.State = "idle"; p.Detail = "수집 완료·링크점검 대기"; }
      else if (now.Hour >= 3) { p.State = "idle"; p.Detail = "오늘 수집 대기"; }
      else { p.State = "idle"; p.Detail = "대기"; }

      if (js != null) {
        string st = JStr(js, "state"); if (st == null) st = JStr(js, "status");
        string stage = JStr(js, "stage"); if (stage == null) stage = JStr(js, "message");
        string lr = JStr(js, "last_run"); if (lr == null) lr = JStr(js, "last_success"); if (lr == null) lr = JStr(js, "updated_at");
        string nr = JStr(js, "next_run");
        if (!string.IsNullOrEmpty(stage)) p.Detail = stage;
        if (!string.IsNullOrEmpty(st)) {
          string s2 = st.ToLower();
          if (s2.Contains("run") || s2.Contains("실행") || s2.Contains("수집 중")) p.State = "running";
          else if (s2.Contains("err") || s2.Contains("fail") || s2.Contains("오류") || s2.Contains("실패")) p.State = "error";
          else p.State = "idle";
        }
        DateTime t;
        if (TryParseKst(lr, out t)) p.Last = FmtT(t, now);
        if (!string.IsNullOrEmpty(nr)) { DateTime t2; if (TryParseKst(nr, out t2)) { if (t2 > now) p.Next = FmtT(t2, now); } else p.Next = nr; }
        if (!loop && !collecting && !linking && p.State != "error") { p.State = "error"; p.Detail = "루프 꺼짐 · " + p.Detail; }
      }
      if (p.Next == "-" || js == null) p.Next = NextOf(now, new int[] { 3, 15 });
      // 오늘 결과 곡 수
      string batch = Path.Combine(b, @"out\batches\karaoke_songs_" + day + ".json");
      if (done && File.Exists(batch) && File.GetLastWriteTime(batch).Date == DateTime.Now.Date && !p.Detail.Contains("링크")) {
        string bj = ReadText(batch);
        if (bj != null) { int cnt = Regex.Matches(bj, "\"title\"").Count; if (cnt > 0 && !p.Detail.Contains("곡")) p.Detail += " " + cnt + "곡"; }
      }
    }

    void CheckNews(Prog p, List<string> cmds, DateTime now) {
      string b = p.Base;
      if (!Directory.Exists(b)) { p.State = "missing"; p.Detail = "설치 중/없음"; p.Last = "-"; p.Next = NextOf(now, new int[] { 9, 12, 15, 21 }); return; }
      if (!File.Exists(Path.Combine(b, "news_collector.py"))) { p.State = "missing"; p.Detail = "설치 중"; p.Last = "-"; p.Next = NextOf(now, new int[] { 9, 12, 15, 21 }); return; }
      bool loop = AnyCmd(cmds, @"realestate_news.*loop\.ps1") || AnyCmd(cmds, @"loop\.ps1.*realestate_news");
      string lk = Path.Combine(b, @"state\run.lock");
      bool running = (File.Exists(lk) && (DateTime.Now - File.GetLastWriteTime(lk)).TotalHours < 2) || AnyCmd(cmds, "news_collector\\.py.*--(auto|slot)");
      string ls = ReadText(Path.Combine(b, @"state\last_success.json"));
      string endK = JStr(ls, "end_kst"); string slot = JStr(ls, "slot");
      DateTime t;
      p.Last = TryParseKst(endK, out t) ? FmtT(t, now) + (slot != null ? " " + slot : "") : "-";
      string log = Latest(Path.Combine(b, "logs"), "run_*.log");
      string lastEnd = null; bool lastFail = false;
      if (log != null) {
        foreach (string L in TailLines(log, 40)) {
          if (L.Contains("끝 slot=")) { lastEnd = L; lastFail = L.Contains("ok=False"); }
        }
      }
      if (running) { p.State = "running"; p.Detail = "수집 중"; }
      else if (!loop) { p.State = "error"; p.Detail = "루프 꺼짐"; }
      else if (lastFail) { p.State = "error"; p.Detail = "마지막 실행 실패"; }
      else { p.State = "idle"; p.Detail = lastEnd != null ? SummarizeNews(lastEnd) : "대기"; }
      p.Next = NextOf(now, new int[] { 9, 12, 15, 21 });
    }
    static string SummarizeNews(string L) {
      Match m = Regex.Match(L, "새기사=(\\d+)");
      Match d = Regex.Match(L, "중복=(\\d+)");
      if (m.Success) return "새 " + m.Groups[1].Value + "건" + (d.Success ? " 중복 " + d.Groups[1].Value : "");
      return "대기";
    }

    void CheckCreators(Prog p, List<string> cmds, DateTime now) {
      string b = p.Base;
      if (!Directory.Exists(b)) { p.State = "missing"; p.Detail = "설치 중/없음"; p.Last = "-"; p.Next = NextOf(now, new int[] { 11 }); return; }
      if (!File.Exists(Path.Combine(b, "run_daily.py"))) { p.State = "missing"; p.Detail = "설치 중"; p.Last = "-"; p.Next = NextOf(now, new int[] { 11 }); return; }
      bool loop = AnyCmd(cmds, "run_loop\\.ps1") || LockAlive(Path.Combine(b, "loop.lock"));
      bool running = AnyCmd(cmds, "run_daily\\.py") || LockAlive(Path.Combine(b, "run.lock")) || Recent(Path.Combine(b, "run.lock"), 60);
      string lr = ReadText(Path.Combine(b, @"data\last_run.json"));
      string fin = JStr(lr, "finished");
      DateTime t;
      p.Last = TryParseKst(fin, out t) ? FmtT(t, now) : "-";
      string log = Latest(Path.Combine(b, "logs"), "rc_*.log");
      string lastStage = null, doneLine = null, errLine = null;
      if (log != null) {
        foreach (string L in TailLines(log, 60)) {
          if (L.Contains("단계 시작:")) lastStage = L.Substring(L.IndexOf("단계 시작:") + 6).Trim();
          if (L.Contains("완료:")) { doneLine = L.Substring(L.IndexOf("완료:") + 3).Trim(); lastStage = null; }
          if (L.Contains("[ERROR]")) errLine = L;
        }
      }
      string loopLog = Path.Combine(b, @"logs\loop.log");
      string lastLoop = null;
      foreach (string L in TailLines(loopLog, 10)) if (L.Contains("run end")) lastLoop = L;
      bool loopFail = lastLoop != null && !lastLoop.Contains("exit=0");
      if (running) { p.State = "running"; p.Detail = lastStage != null ? lastStage : "수집 중"; }
      else if (!loop) { p.State = "error"; p.Detail = "루프 꺼짐"; }
      else if (loopFail) { p.State = "error"; p.Detail = "마지막 실행 실패"; }
      else { p.State = "idle"; p.Detail = doneLine != null ? doneLine.Replace("신규", "새").Replace(" 오류", " 오류") : "대기"; }
      p.Next = NextOf(now, new int[] { 11 });
    }

    public void Refresh_() {
      try {
        DateTime now = NowKst();
        List<string> cmds = CmdLines();
        CheckKaraoke(progs[0], cmds, now);
        CheckNews(progs[1], cmds, now);
        CheckCreators(progs[2], cmds, now);
        lastCheck = now;
        StringBuilder sb = new StringBuilder("BIDGUARD");
        foreach (Prog p in progs) { sb.Append("\n" + p.Name + ": " + p.Detail); }
        string tip = sb.ToString(); if (tip.Length > 63) tip = tip.Substring(0, 63);
        tray.Text = tip;
        Icon old = tray.Icon;
        Color oc = Overall();
        int key = oc.ToArgb();
        if (old == null || key != trayColorKey) {
          tray.Icon = MakeIcon(oc);
          trayColorKey = key;
          if (old != null) { IntPtr oh = old.Handle; old.Dispose(); DestroyIcon(oh); }
        }
        Invalidate();
        KeepTop();
        WriteSnapshot(now);
      } catch (Exception ex) {
        try {
          if (ex.Message != lastErrMsg || (DateTime.Now - lastErrLog).TotalMinutes >= 10) {
            File.AppendAllText(Path.Combine(MonDir, "monitor.log"), DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " 갱신 오류: " + ex.Message + "\r\n", Encoding.UTF8);
            lastErrLog = DateTime.Now; lastErrMsg = ex.Message;
          }
        } catch {}
      }
    }
    void WriteSnapshot(DateTime now) {
      try {
        StringBuilder sb = new StringBuilder();
        sb.Append("확인 " + now.ToString("yyyy-MM-dd HH:mm:ss") + " KST\r\n");
        foreach (Prog p in progs) sb.Append(p.Name + "\t" + p.State + "\t" + p.Detail + "\t마지막 " + p.Last + "\t다음 " + p.Next + "\r\n");
        sb.Append("창 표시=" + Visible + " 접힘=" + collapsed + " 위치=" + Left + "," + Top + " 크기=" + Width + "x" + Height + "\r\n");
        File.WriteAllText(Path.Combine(MonDir, "snapshot.txt"), sb.ToString(), Encoding.UTF8);
      } catch {}
    }
    static Icon MakeIcon(Color c) {
      using (Bitmap bmp = new Bitmap(16, 16)) {
        using (Graphics g = Graphics.FromImage(bmp)) {
          g.SmoothingMode = SmoothingMode.AntiAlias;
          g.Clear(Color.Transparent);
          using (SolidBrush b = new SolidBrush(c)) g.FillEllipse(b, 1, 1, 13, 13);
          using (Pen p = new Pen(Color.White, 1.2f)) g.DrawEllipse(p, 1, 1, 13, 13);
        }
        IntPtr h = bmp.GetHicon();
        try { using (Icon tmp = Icon.FromHandle(h)) { return (Icon)tmp.Clone(); } }
        finally { DestroyIcon(h); }
      }
    }
    protected override void OnFormClosed(FormClosedEventArgs e) { tray.Visible = false; base.OnFormClosed(e); }
  }
}
'@

try {
  Add-Type -TypeDefinition $cs -ReferencedAssemblies System.Windows.Forms, System.Drawing, System.Management -ErrorAction Stop
} catch { MLog ('컴파일 오류: ' + $_.Exception.Message); exit 1 }

[System.Windows.Forms.Application]::EnableVisualStyles()
try {
  $form = New-Object BgMon.MonitorForm
  [System.Windows.Forms.Application]::Run($form)
} catch { MLog ('실행 오류: ' + $_.Exception.ToString()) }
MLog '모니터 종료'
