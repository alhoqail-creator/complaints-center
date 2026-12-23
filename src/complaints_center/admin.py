import datetime as dt, json, os, tempfile
from flask import Blueprint, g, request, render_template, redirect, url_for, flash, abort, send_file
from werkzeug.security import generate_password_hash
from .db import get_db, backup_to, restore_from, backup_dir, db_path, load_config, save_config, data_dir
from .auth import require, audit, can
from .models import MODULES, ACTIONS, LISTS, KPIS, DEFAULT_SETTINGS
from . import calc
from .i18n import translate

bp = Blueprint("admin", __name__, url_prefix="/admin")


def T(s):
    return translate(s, g.get("lang", "en"))


# ------------------------------------------------------------------ settings
SETTING_GROUPS = [
    ("General", [("app_name", "Application / dashboard name", "text"), ("port", "Local port (restart needed)", "int")]),
    ("SLA (working days)", [("gen_sla_overall", "Overall general complaint SLA", "num"), ("gen_sla_employee", "Employee general complaint SLA", "num"),
                            ("cst_sla_default", "Default CST operational SLA (if blank)", "num"),
                            ("weekend", "Weekend days (Python weekday numbers, Mon=0 ... Fri=4, Sat=5)", "text")]),
    ("CSAT", [("csat_max", "CSAT scale maximum", "num"), ("csat_satisfied", "Satisfied if score >=", "num"),
              ("csat_dissatisfied", "Dissatisfied if score <=", "num")]),
    ("KPI scoring", [("kpi_cap", "Max achievement per KPI (1.2 = 120%)", "num"), ("rating_exceeds", "Rating 'Exceeds' if score >=", "num"),
                     ("rating_meets", "Rating 'Meets' if score >=", "num"), ("rating_partial", "Rating 'Partially Meets' if score >=", "num"),
                     ("vacation_default", "Default annual vacation entitlement (days)", "int")]),
    ("Escalations", [("esc_enabled", "Escalations enabled (1 = yes, 0 = no)", "int"),
                     ("esc_gen_l1_days", "General: Level 1 when unresolved working days >", "num"),
                     ("esc_gen_l2_days", "General: Level 2 when unresolved working days >", "num"),
                     ("esc_cst_level", "CST overdue cases escalate to level (1 or 2)", "int"),
                     ("esc_l1_name", "Level 1 recipient name (Team Lead)", "text"), ("esc_l1_email", "Level 1 recipient e-mail", "text"),
                     ("esc_l2_name", "Level 2 recipient name (Manager)", "text"), ("esc_l2_email", "Level 2 recipient e-mail", "text"),
                     ("esc_cc_owner", "CC the complaint owner (1 = yes)", "int")]),
    ("Email Templates", [("email_subject_en", "Subject (English)", "text"), ("email_body_en", "Body (English)", "textarea"),
                         ("email_subject_ar", "Subject (Arabic)", "text"), ("email_body_ar", "Body (Arabic)", "textarea")]),
]


@bp.route("/settings", methods=["GET", "POST"])
@require("settings")
def settings():
    db = get_db()
    tab = request.args.get("tab", "general")
    if request.method == "POST":
        if not can("settings", "edit"):
            abort(403)
        part = request.form.get("_part")
        if part == "settings":
            for _, items in SETTING_GROUPS:
                for k, _l, _t in items:
                    if k in request.form:
                        db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?,?)", (k, request.form[k].replace("\r\n", "\n")))
        elif part == "kpi":
            for k, *_ in KPIS:
                try:
                    db.execute("INSERT OR REPLACE INTO kpi_targets(username, kpi, target, weight) VALUES ('*',?,?,?)",
                               (k, float(request.form[f"t_{k}"]), float(request.form[f"w_{k}"]) / 100))
                except (KeyError, ValueError):
                    flash(f"{k}: invalid value", "danger")
        elif part == "list":
            key = request.form.get("list_key")
            if key in LISTS:
                vals = [v.strip() for v in request.form.get("values", "").splitlines() if v.strip()]
                db.execute("DELETE FROM lists WHERE list_key=?", (key,))
                for i, v in enumerate(vals):
                    db.execute("INSERT INTO lists(list_key, value, sort) VALUES (?,?,?)", (key, v, i))
        db.commit()
        audit("settings", "settings", part)
        flash(T("Saved."), "success")
        return redirect(url_for("admin.settings", tab=tab))
    s = calc.settings()
    kpi_t = calc.kpi_targets()
    lists = {k: calc.list_values(k) for k in LISTS}
    total_w = sum(w for _, w in kpi_t.values())
    return render_template("settings.html", groups=SETTING_GROUPS, s=s, tab=tab, KPIS=KPIS, kpi_t=kpi_t, lists=lists, LISTS=LISTS, total_w=total_w)


# ------------------------------------------------------------------ users
@bp.route("/users")
@require("admin")
def users():
    rows = get_db().execute("SELECT u.*, r.name AS role_name FROM users u LEFT JOIN roles r ON r.id=u.role_id ORDER BY u.username").fetchall()
    return render_template("admin_users.html", rows=rows)


@bp.route("/users/new", methods=["GET", "POST"])
@bp.route("/users/<int:uid>", methods=["GET", "POST"])
@require("admin")
def user_edit(uid=None):
    db = get_db()
    rec = dict(db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() or {}) if uid else {"active": 1, "lang": "en"}
    if uid and not rec:
        abort(404)
    if request.method == "POST":
        if not can("admin", "edit" if uid else "add"):
            abort(403)
        f = request.form
        un = f.get("username", "").strip()
        if not un:
            flash("Username is required", "danger")
        elif db.execute("SELECT id FROM users WHERE username=? COLLATE NOCASE AND id<>?", (un, uid or -1)).fetchone():
            flash("Username already exists", "danger")
        else:
            vals = (un, f.get("full_name"), f.get("email"), int(f.get("role_id") or 0) or None, f.get("employee") or None,
                    1 if f.get("active") else 0, f.get("lang", "en"))
            if uid:
                if uid == g.user["id"] and not f.get("active"):
                    flash("You cannot deactivate yourself.", "danger")
                    return redirect(request.url)
                db.execute("UPDATE users SET username=?, full_name=?, email=?, role_id=?, employee=?, active=?, lang=? WHERE id=?", (*vals, uid))
                if f.get("password"):
                    db.execute("UPDATE users SET password_hash=?, must_change=? WHERE id=?",
                               (generate_password_hash(f["password"]), 1 if f.get("must_change") else 0, uid))
                audit("user_update", "users", uid)
            else:
                pw = f.get("password") or "changeme"
                cur = db.execute("INSERT INTO users(username, full_name, email, role_id, employee, active, lang, password_hash, must_change, created_at) "
                                 "VALUES (?,?,?,?,?,?,?,?,1,?)", (*vals, generate_password_hash(pw), dt.datetime.now().isoformat(timespec="seconds")))
                audit("user_create", "users", cur.lastrowid)
            db.commit()
            flash(T("Saved."), "success")
            return redirect(url_for("admin.users"))
        rec.update(request.form.to_dict())
    roles = db.execute("SELECT * FROM roles ORDER BY id").fetchall()
    team = db.execute("SELECT username, full_name FROM team ORDER BY full_name").fetchall()
    return render_template("admin_user_form.html", rec=rec, uid=uid, roles=roles, team=team)


@bp.route("/users/<int:uid>/delete", methods=["POST"])
@require("admin", "delete")
def user_delete(uid):
    if uid == g.user["id"]:
        flash("You cannot delete yourself.", "danger")
    else:
        db = get_db()
        db.execute("DELETE FROM users WHERE id=?", (uid,))
        db.commit()
        audit("user_delete", "users", uid)
        flash(T("Deleted."), "success")
    return redirect(url_for("admin.users"))


@bp.route("/users/bulk-create", methods=["POST"])
@require("admin", "add")
def users_bulk():
    """Create a login for every team member that has none (role Agent, password = username, must change)."""
    db = get_db()
    rid = db.execute("SELECT id FROM roles WHERE name='Agent'").fetchone()
    n = 0
    for t in db.execute("SELECT * FROM team WHERE coalesce(status,'Active')='Active'").fetchall():
        if not db.execute("SELECT 1 FROM users WHERE username=? COLLATE NOCASE", (t["username"],)).fetchone():
            db.execute("INSERT INTO users(username, full_name, email, role_id, employee, active, lang, password_hash, must_change, created_at) "
                       "VALUES (?,?,?,?,?,1,'en',?,1,?)", (t["username"], t["full_name"], t["email"], rid["id"] if rid else None, t["username"],
                                                           generate_password_hash(t["username"]), dt.datetime.now().isoformat(timespec="seconds")))
            n += 1
    db.commit()
    audit("users_bulk_create", "users", "", str(n))
    flash(f"{n} user(s) created. Initial password = username (must be changed at first login).", "success")
    return redirect(url_for("admin.users"))


# ------------------------------------------------------------------ roles
@bp.route("/roles")
@require("admin")
def roles():
    rows = [dict(r) for r in get_db().execute("SELECT r.*, (SELECT count(*) FROM users u WHERE u.role_id=r.id) AS n FROM roles r ORDER BY id")]
    for r in rows:
        r["perms"] = json.loads(r["perms"] or "{}")
    return render_template("admin_roles.html", rows=rows, MODULES=MODULES, ACTIONS=ACTIONS)


@bp.route("/roles/new", methods=["GET", "POST"])
@bp.route("/roles/<int:rid>", methods=["GET", "POST"])
@require("admin")
def role_edit(rid=None):
    db = get_db()
    rec = dict(db.execute("SELECT * FROM roles WHERE id=?", (rid,)).fetchone() or {}) if rid else {"scope": "all", "perms": "{}"}
    if request.method == "POST":
        if not can("admin", "edit" if rid else "add"):
            abort(403)
        perms = {m: [a for a, *_ in ACTIONS if request.form.get(f"p_{m}_{a}")] for m, *_ in MODULES}
        for m in perms:  # any action implies view
            if perms[m] and "view" not in perms[m]:
                perms[m].insert(0, "view")
        name = request.form.get("name", "").strip()
        if rid and rec.get("name") == "Administrator":
            perms["admin"] = [a for a, *_ in ACTIONS]  # never lock out administrators
        if not name:
            flash("Name is required", "danger")
        else:
            try:
                if rid:
                    db.execute("UPDATE roles SET name=?, description=?, scope=?, perms=? WHERE id=?",
                               (name, request.form.get("description"), request.form.get("scope", "all"), json.dumps(perms), rid))
                else:
                    db.execute("INSERT INTO roles(name, description, scope, perms) VALUES (?,?,?,?)",
                               (name, request.form.get("description"), request.form.get("scope", "all"), json.dumps(perms)))
                db.commit()
                audit("role_save", "roles", rid or name)
                flash(T("Saved."), "success")
                return redirect(url_for("admin.roles"))
            except Exception as ex:
                flash(str(ex), "danger")
    rec["perms_d"] = json.loads(rec.get("perms") or "{}")
    return render_template("admin_role_form.html", rec=rec, rid=rid, MODULES=MODULES, ACTIONS=ACTIONS)


@bp.route("/roles/<int:rid>/delete", methods=["POST"])
@require("admin", "delete")
def role_delete(rid):
    db = get_db()
    r = db.execute("SELECT name, (SELECT count(*) FROM users WHERE role_id=?) n FROM roles WHERE id=?", (rid, rid)).fetchone()
    if r and r["name"] != "Administrator" and r["n"] == 0:
        db.execute("DELETE FROM roles WHERE id=?", (rid,))
        db.commit()
        audit("role_delete", "roles", rid)
        flash(T("Deleted."), "success")
    else:
        flash("A role in use (or the Administrator role) cannot be deleted.", "danger")
    return redirect(url_for("admin.roles"))


# ------------------------------------------------------------------ backup / database
@bp.route("/backup", methods=["GET", "POST"])
@require("admin")
def backup():
    if request.method == "POST":
        act = request.form.get("act")
        if act == "restore" and request.files.get("file"):
            if not can("admin", "import"):
                abort(403)
            fd, tmp = tempfile.mkstemp(suffix=".db"); os.close(fd)
            request.files["file"].save(tmp)
            try:
                restore_from(tmp)
                audit("restore", "database")
                flash("Database restored. A copy of the previous data was saved in the backups folder.", "success")
            except Exception as ex:
                flash(f"Restore failed: {ex}", "danger")
            finally:
                os.remove(tmp)
        elif act == "restore_local":
            name = os.path.basename(request.form.get("name", ""))
            p = os.path.join(backup_dir(), name)
            if os.path.exists(p):
                try:
                    restore_from(p)
                    audit("restore", "database", name)
                    flash("Database restored.", "success")
                except Exception as ex:
                    flash(f"Restore failed: {ex}", "danger")
        elif act == "path":
            newp = request.form.get("db_path", "").strip()
            cfg = load_config()
            if newp:
                if not os.path.isdir(os.path.dirname(newp) or "."):
                    flash("Folder does not exist.", "danger")
                    return redirect(url_for("admin.backup"))
                if not os.path.exists(newp):
                    backup_to(newp)  # copy current data to the new location
                cfg["db_path"] = newp
            else:
                cfg.pop("db_path", None)
            save_config(cfg)
            audit("db_path", "database", newp)
            flash("Database location changed. Please close and re-open the application.", "warning")
        elif act == "now":
            name = f"manual_{dt.datetime.now():%Y%m%d_%H%M%S}.db"
            backup_to(os.path.join(backup_dir(), name))
            flash(f"Backup saved: {name}", "success")
        return redirect(url_for("admin.backup"))
    files = sorted(((f, os.path.getsize(os.path.join(backup_dir(), f)), dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(backup_dir(), f))))
                    for f in os.listdir(backup_dir()) if f.endswith(".db")), key=lambda x: x[2], reverse=True)
    counts = {t: get_db().execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("general", "cst", "tasks", "meetings", "users", "escalations")}
    return render_template("admin_backup.html", files=files, path=db_path(), data_dir=data_dir(), bdir=backup_dir(), counts=counts,
                           size=os.path.getsize(db_path()) if os.path.exists(db_path()) else 0)


@bp.route("/backup/download")
@require("admin", "export")
def backup_download():
    fd, tmp = tempfile.mkstemp(suffix=".db"); os.close(fd)
    backup_to(tmp)
    audit("backup_download", "database")
    return send_file(tmp, as_attachment=True, download_name=f"complaints_center_backup_{dt.datetime.now():%Y%m%d_%H%M}.db")


@bp.route("/audit")
@require("admin")
def audit_log():
    q = request.args.get("q", "").strip()
    sql, args = "SELECT * FROM audit", []
    if q:
        sql += " WHERE username LIKE ? OR action LIKE ? OR entity LIKE ? OR details LIKE ?"
        args = [f"%{q}%"] * 4
    rows = get_db().execute(sql + " ORDER BY id DESC LIMIT 500", args).fetchall()
    return render_template("admin_audit.html", rows=rows, q=q)
