import json, datetime as dt
from functools import wraps
from flask import Blueprint, g, session, redirect, url_for, request, render_template, flash, abort
from werkzeug.security import check_password_hash, generate_password_hash
from .db import get_db

bp = Blueprint("auth", __name__)


def audit(action, entity="", record_id="", details=""):
    try:
        db = get_db()
        db.execute("INSERT INTO audit(ts, username, action, entity, record_id, details) VALUES (?,?,?,?,?,?)",
                   (dt.datetime.now().isoformat(timespec="seconds"), (g.get("user") or {}).get("username", "-"), action, entity,
                    str(record_id), (details or "")[:2000]))
        db.commit()
    except Exception:
        pass


def load_user():
    g.user = None
    uid = session.get("uid")
    if not uid:
        return
    r = get_db().execute("SELECT u.*, r.name AS role_name, r.scope, r.perms FROM users u LEFT JOIN roles r ON r.id=u.role_id WHERE u.id=? AND u.active=1",
                         (uid,)).fetchone()
    if not r:
        session.clear()
        return
    u = dict(r)
    u["perms"] = json.loads(u["perms"] or "{}")
    u["is_admin"] = "view" in u["perms"].get("admin", [])
    g.user = u


def can(module, action="view"):
    u = g.get("user")
    return bool(u) and action in u["perms"].get(module, [])


def require(module, action="view"):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            if not g.get("user"):
                return redirect(url_for("auth.login", next=request.path))
            if g.user.get("must_change") and request.endpoint not in ("auth.password", "auth.logout", "static"):
                return redirect(url_for("auth.password"))
            if not can(module, action):
                abort(403)
            return fn(*a, **k)
        return wrapper
    return deco


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **k):
        if not g.get("user"):
            return redirect(url_for("auth.login", next=request.path))
        if g.user.get("must_change") and request.endpoint not in ("auth.password", "auth.logout"):
            return redirect(url_for("auth.password"))
        return fn(*a, **k)
    return wrapper


@bp.route("/login", methods=["GET", "POST"])
def login():
    from .i18n import translate
    err = None
    if request.method == "POST":
        un, pw = request.form.get("username", "").strip(), request.form.get("password", "")
        r = get_db().execute("SELECT * FROM users WHERE username=? COLLATE NOCASE AND active=1", (un,)).fetchone()
        if r and check_password_hash(r["password_hash"], pw):
            session.clear()
            session["uid"] = r["id"]
            session["lang"] = r["lang"] or "en"
            session.permanent = True
            db = get_db()
            db.execute("UPDATE users SET last_login=? WHERE id=?", (dt.datetime.now().isoformat(timespec="seconds"), r["id"]))
            db.commit()
            load_user()
            audit("login")
            nxt = request.args.get("next") or url_for("main.home")
            return redirect(nxt if nxt.startswith("/") else url_for("main.home"))
        err = translate("Invalid username or password.", session.get("lang", "en"))
    return render_template("login.html", err=err)


@bp.route("/logout")
def logout():
    audit("logout")
    lang = session.get("lang", "en")
    session.clear()
    session["lang"] = lang
    return redirect(url_for("auth.login"))


@bp.route("/password", methods=["GET", "POST"])
@login_required
def password():
    from .i18n import translate as T
    lang = session.get("lang", "en")
    if request.method == "POST":
        cur, new, conf = request.form.get("current", ""), request.form.get("new", ""), request.form.get("confirm", "")
        r = get_db().execute("SELECT password_hash FROM users WHERE id=?", (g.user["id"],)).fetchone()
        if not check_password_hash(r["password_hash"], cur):
            flash(T("Invalid username or password.", lang), "danger")
        elif new != conf:
            flash(T("Passwords do not match.", lang), "danger")
        elif len(new) < 6:
            flash(T("Password must be at least 6 characters.", lang), "danger")
        else:
            db = get_db()
            db.execute("UPDATE users SET password_hash=?, must_change=0 WHERE id=?", (generate_password_hash(new), g.user["id"]))
            db.commit()
            audit("password_change")
            flash(T("Password changed.", lang), "success")
            return redirect(url_for("main.home"))
    return render_template("password.html")


@bp.route("/lang/<code>")
def set_lang(code):
    code = "ar" if code == "ar" else "en"
    session["lang"] = code
    if g.get("user"):
        db = get_db()
        db.execute("UPDATE users SET lang=? WHERE id=?", (code, g.user["id"]))
        db.commit()
    return redirect(request.referrer or url_for("main.home"))
