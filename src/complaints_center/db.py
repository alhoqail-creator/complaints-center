import json, os, sqlite3, shutil, datetime as dt
from flask import g
from werkzeug.security import generate_password_hash
from .models import ENTITIES, LISTS, DEFAULT_SETTINGS, TEAM_SEED, ROLE_SEED, KPIS

APP_DIR = os.path.dirname(os.path.abspath(__file__))


def data_dir():
    d = os.environ.get("CC_DATA_DIR")
    if not d:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "stcComplaintsCenter", "data")
    os.makedirs(d, exist_ok=True)
    return d


def config_path():
    return os.path.join(data_dir(), "config.json")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    with open(config_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def db_path():
    p = load_config().get("db_path")
    return p if p else os.path.join(data_dir(), "complaints_center.db")


def backup_dir():
    d = os.path.join(os.path.dirname(db_path()), "backups")
    os.makedirs(d, exist_ok=True)
    return d


def connect(path=None):
    con = sqlite3.connect(path or db_path(), timeout=30, detect_types=0)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(e=None):
    d = g.pop("db", None)
    if d is not None:
        d.close()


SQLTYPE = {"int": "INTEGER", "num": "REAL"}


def col_type(f):
    if f["type"].startswith("ref:"):
        return "INTEGER"
    return SQLTYPE.get(f["type"], "TEXT")


def init_db(con=None):
    own = con is None
    con = con or connect()
    cur = con.cursor()
    for name, e in ENTITIES.items():
        cols = ", ".join(f'"{f["name"]}" {col_type(f)}' for f in e["fields"])
        cur.execute(f'CREATE TABLE IF NOT EXISTS {e["table"]} (id INTEGER PRIMARY KEY AUTOINCREMENT, {cols}, '
                    f'created_at TEXT, created_by TEXT, updated_at TEXT, updated_by TEXT)')
        existing = {r[1] for r in cur.execute(f'PRAGMA table_info({e["table"]})')}
        for f in e["fields"]:  # lightweight migration for new fields
            if f["name"] not in existing:
                cur.execute(f'ALTER TABLE {e["table"]} ADD COLUMN "{f["name"]}" {col_type(f)}')
        if e.get("key"):
            cur.execute(f'CREATE INDEX IF NOT EXISTS ix_{e["table"]}_key ON {e["table"]}("{e["key"]}")')
        if e.get("owner"):
            cur.execute(f'CREATE INDEX IF NOT EXISTS ix_{e["table"]}_owner ON {e["table"]}("{e["owner"]}")')
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS lists (id INTEGER PRIMARY KEY AUTOINCREMENT, list_key TEXT, value TEXT, sort INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS roles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, description TEXT, scope TEXT DEFAULT 'all', perms TEXT);
    CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE COLLATE NOCASE, full_name TEXT, email TEXT,
        password_hash TEXT, role_id INTEGER REFERENCES roles(id), employee TEXT, active INTEGER DEFAULT 1, lang TEXT DEFAULT 'en',
        must_change INTEGER DEFAULT 0, last_login TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, username TEXT, action TEXT, entity TEXT, record_id TEXT, details TEXT);
    CREATE TABLE IF NOT EXISTS calendar (username TEXT, day TEXT, code TEXT, note TEXT, PRIMARY KEY (username, day));
    CREATE TABLE IF NOT EXISTS kpi_targets (username TEXT, kpi TEXT, target REAL, weight REAL, PRIMARY KEY (username, kpi));
    CREATE TABLE IF NOT EXISTS monthly_totals (month TEXT PRIMARY KEY, total INTEGER, entered_by TEXT, notes TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS task_updates (id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER, ts TEXT, username TEXT, pct INTEGER, status TEXT, note TEXT);
    CREATE TABLE IF NOT EXISTS escalations (id INTEGER PRIMARY KEY AUTOINCREMENT, entity TEXT, record_id INTEGER, ref TEXT, level INTEGER,
        owner TEXT, wd REAL, sla REAL, reason TEXT, status TEXT DEFAULT 'Open', created_at TEXT, updated_at TEXT, updated_by TEXT, notes TEXT,
        email_sent_at TEXT, UNIQUE(entity, record_id, level));
    """)
    # seed
    for k, v in DEFAULT_SETTINGS.items():
        cur.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, v))
    if not cur.execute("SELECT 1 FROM lists LIMIT 1").fetchone():
        for key, (_, _, vals) in LISTS.items():
            for i, v in enumerate(vals):
                cur.execute("INSERT INTO lists(list_key, value, sort) VALUES (?,?,?)", (key, v, i))
    else:
        present = {r[0] for r in cur.execute("SELECT DISTINCT list_key FROM lists")}
        for key, (_, _, vals) in LISTS.items():
            if key not in present:
                for i, v in enumerate(vals):
                    cur.execute("INSERT INTO lists(list_key, value, sort) VALUES (?,?,?)", (key, v, i))
    if not cur.execute("SELECT 1 FROM roles LIMIT 1").fetchone():
        for name, r in ROLE_SEED.items():
            cur.execute("INSERT INTO roles(name, description, scope, perms) VALUES (?,?,?,?)", (name, r["desc"], r["scope"], json.dumps(r["perms"])))
    now = dt.datetime.now().isoformat(timespec="seconds")
    if not cur.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        rid = cur.execute("SELECT id FROM roles WHERE name='Administrator'").fetchone()[0]
        cur.execute("INSERT INTO users(username, full_name, password_hash, role_id, must_change, created_at) VALUES (?,?,?,?,1,?)",
                    ("admin", "Administrator", generate_password_hash("admin123"), rid, now))
    if not cur.execute("SELECT 1 FROM team LIMIT 1").fetchone():
        for u, n, em in TEAM_SEED:
            cur.execute("INSERT INTO team(username, full_name, email, status, created_at, created_by) VALUES (?,?,?,?,?,?)",
                        (u, n, em, "Active", now, "setup"))
    for k, en, ar, t, w, fmt in KPIS:
        cur.execute("INSERT OR IGNORE INTO kpi_targets(username, kpi, target, weight) VALUES ('*',?,?,?)", (k, t, w))
    con.commit()
    if own:
        con.close()


def auto_backup(keep=14):
    """Daily copy of the database (kept for `keep` days)."""
    src = db_path()
    if not os.path.exists(src):
        return
    name = f"auto_{dt.date.today().isoformat()}.db"
    dst = os.path.join(backup_dir(), name)
    if not os.path.exists(dst):
        con = connect(src)
        bk = sqlite3.connect(dst)
        con.backup(bk)
        bk.close(); con.close()
    autos = sorted(f for f in os.listdir(backup_dir()) if f.startswith("auto_"))
    for f in autos[:-keep]:
        try:
            os.remove(os.path.join(backup_dir(), f))
        except OSError:
            pass


def backup_to(path):
    con = connect()
    bk = sqlite3.connect(path)
    con.backup(bk)
    bk.close(); con.close()


def restore_from(path):
    test = sqlite3.connect(path)
    names = {r[0] for r in test.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    test.close()
    if not {"general", "users", "roles"} <= names:
        raise ValueError("Not a Complaints Center database")
    backup_to(os.path.join(backup_dir(), f"before_restore_{dt.datetime.now():%Y%m%d_%H%M%S}.db"))
    src = sqlite3.connect(path)
    dst = connect()
    src.backup(dst)
    src.close(); dst.close()
    init_db()
