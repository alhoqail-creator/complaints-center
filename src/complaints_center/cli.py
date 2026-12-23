"""Command-line entry points installed by pip.

  complaints-center            start the app (or open the browser if it is already running)
  complaints-center --stop     stop the running app
  complaints-center-shortcut   create Desktop + Start-menu shortcuts (Windows)
"""
import os, sys, time, threading, webbrowser, urllib.request, sqlite3, subprocess


def _port():
    try:
        from .db import db_path
        con = sqlite3.connect(db_path())
        r = con.execute("SELECT value FROM settings WHERE key='port'").fetchone()
        con.close()
        return int(r[0]) if r else 8765
    except Exception:
        return 8765


def _running(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
            return r.read().decode() == "ok"
    except Exception:
        return False


def _log_path():
    from .db import data_dir
    return os.path.join(data_dir(), "app.log")


def stop():
    from .db import data_dir
    port = _port()
    try:
        tok = open(os.path.join(data_dir(), "secret.key")).read().strip()[:16]
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/internal/stop?t={tok}", method="POST"), timeout=3)
        print("Complaints Center stopped.")
    except Exception:
        print("Complaints Center is not running.")


def main():
    if "--stop" in sys.argv:
        return stop()
    port = _port()
    url = f"http://127.0.0.1:{port}/"
    if _running(port):
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        print(f"Already running at {url}")
        return
    if sys.stdout is None or "pythonw" in os.path.basename(sys.executable).lower():
        f = open(_log_path(), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f
    print(time.strftime("%Y-%m-%d %H:%M:%S"), f"Complaints Center running at {url}  (close with Ctrl+C or the 'Exit application' menu)")
    from . import create_app
    from waitress import serve
    app = create_app()
    if "--no-browser" not in sys.argv:
        def open_later():
            for _ in range(40):
                if _running(port):
                    break
                time.sleep(0.25)
            webbrowser.open(url)
        threading.Thread(target=open_later, daemon=True).start()
    serve(app, host="127.0.0.1", port=port, threads=8, ident="ComplaintsCenter")


def shortcut():
    """Create Windows shortcuts that start the app without a console window."""
    if os.name != "nt":
        print("Shortcuts are only created on Windows. Start the app with:  complaints-center")
        return
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(exe):
        exe = sys.executable
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "icon.ico")
    ps = f"""
$w = New-Object -ComObject WScript.Shell
$sm = Join-Path ([Environment]::GetFolderPath('Programs')) 'Complaints Center'
New-Item -ItemType Directory -Force -Path $sm | Out-Null
foreach ($p in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Complaints Center.lnk'), (Join-Path $sm 'Complaints Center.lnk'))) {{
  $l = $w.CreateShortcut($p); $l.TargetPath = '{exe}'; $l.Arguments = '-m complaints_center'; $l.IconLocation = '{icon}'; $l.Save() }}
$l = $w.CreateShortcut((Join-Path $sm 'Stop Complaints Center.lnk')); $l.TargetPath = '{exe}'; $l.Arguments = '-m complaints_center --stop'; $l.IconLocation = '{icon}'; $l.Save()
"""
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], check=False)
    print("Shortcuts created on the Desktop and in the Start menu (Complaints Center).")


if __name__ == "__main__":
    main()
