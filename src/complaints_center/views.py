import datetime as dt, json, os, signal, threading
from flask import Blueprint, g, request, render_template, redirect, url_for, flash, abort, jsonify, send_file
from .db import get_db
from .auth import require, login_required, can, audit
from . import calc
from .calc import MONTHS, PERIODS
from .models import KPIS, CAL_CODES
from .i18n import translate
from .escalation import run_checks, visible_escalations, render_email

bp = Blueprint("main", __name__)


def T(s):
    return translate(s, g.get("lang", "en"))


def period_args(default_period="YTD"):
    td = dt.date.today()
    year = int(request.args.get("year") or td.year)
    period = request.args.get("period") or default_period
    month = int(request.args.get("month") or (td.month if year == td.year else 12))
    dfrom, dto = request.args.get("from"), request.args.get("to")
    if period == "Custom" and not (dfrom and dto):
        period = "YTD"
    s, e = calc.period_range(year, period, month, dfrom, dto)
    return dict(year=year, period=period, month=month, dfrom=dfrom or s.isoformat(), dto=dto or e.isoformat(), s=s, e=e)


@bp.route("/")
@login_required
def home():
    for m, mod in (("dashboard", "main.dashboard"), ("general", "crud.list_view"), ("tasks", "main.tasks_hub")):
        if can(m):
            return redirect(url_for(mod, name="general") if m == "general" else url_for(mod))
    return render_template("error.html", code="", msg=T("You do not have permission for this action."))


@bp.route("/dashboard")
@require("dashboard")
def dashboard():
    run_checks()
    p = period_args()
    scope = calc.scope_owner(g.user)
    emp = (request.args.get("emp") or "").lower() or None
    data = calc.dashboard(p["s"], p["e"], emp, p["year"], scope)
    team = [(u["username"], u["full_name"]) for u in calc.team_map().values() if (u.get("status") or "Active") == "Active"]
    return render_template("dashboard.html", p=p, d=data, emp=emp or "", team=sorted(team, key=lambda x: x[1] or ""), MONTHS=MONTHS,
                           PERIODS=PERIODS, years=range(dt.date.today().year - 3, dt.date.today().year + 3))


# ------------------------------------------------------------------ employee performance
@bp.route("/performance")
@require("performance")
def performance_index():
    own = calc.scope_owner(g.user)
    if own:
        return redirect(url_for("main.performance", username=g.user.get("employee") or "-"))
    p = period_args()
    data = calc.dashboard(p["s"], p["e"], None, p["year"], None)
    return render_template("performance_index.html", p=p, team=data["team"], MONTHS=MONTHS, PERIODS=PERIODS,
                           years=range(dt.date.today().year - 3, dt.date.today().year + 3))


@bp.route("/performance/<username>", methods=["GET", "POST"])
@require("performance")
def performance(username):
    own = calc.scope_owner(g.user)
    if own and username.lower() != own:
        abort(403)
    emp = calc.team_map().get(username.lower())
    if not emp:
        abort(404)
    db = get_db()
    if request.method == "POST" and can("performance", "edit"):
        for k, *_ in KPIS:
            t, w = request.form.get(f"t_{k}"), request.form.get(f"w_{k}")
            if request.form.get("reset"):
                db.execute("DELETE FROM kpi_targets WHERE username=? AND kpi=?", (emp["username"], k))
                continue
            try:
                t = float(t); w = float(w) / 100
            except (TypeError, ValueError):
                continue
            db.execute("INSERT OR REPLACE INTO kpi_targets(username, kpi, target, weight) VALUES (?,?,?,?)", (emp["username"], k, t, w))
        db.commit()
        audit("kpi_targets", "performance", emp["username"])
        flash(T("Saved."), "success")
        return redirect(request.url)
    p = period_args()
    perf = calc.employee_perf(emp["username"], p["year"], p["period"], p["month"], p["dfrom"], p["dto"])
    adjs = db.execute("SELECT * FROM adjustments WHERE lower(username)=? ORDER BY adj_date DESC", (emp["username"].lower(),)).fetchall()
    custom = {r["kpi"] for r in db.execute("SELECT kpi FROM kpi_targets WHERE username=?", (emp["username"],))}
    return render_template("performance.html", emp=emp, p=p, perf=perf, adjs=adjs, KPIS=KPIS, MONTHS=MONTHS, PERIODS=PERIODS, custom=custom,
                           years=range(dt.date.today().year - 3, dt.date.today().year + 3))


# ------------------------------------------------------------------ calendar
@bp.route("/calendar")
@require("calendar")
def calendar():
    td = dt.date.today()
    year = int(request.args.get("year") or (td.year if td.month < 12 else td.year + 1))
    month = int(request.args.get("month") or (td.month if year == td.year else 1))
    view = request.args.get("view", "month")
    db = get_db()
    members = [dict(r) for r in db.execute("SELECT * FROM team WHERE coalesce(status,'Active')='Active' ORDER BY full_name")]
    marks = {}
    for r in db.execute("SELECT * FROM calendar WHERE day LIKE ?", (f"{year}-%",)):
        marks[(r["username"].lower(), r["day"])] = r["code"]
    hol = calc.holidays()
    wk = calc.weekend()
    s, e = calc.month_range(year, month)
    days = [s + dt.timedelta(days=i) for i in range((e - s).days + 1)]
    # per-member monthly & annual counts
    summary = []
    ent_default = int(calc.sf("vacation_default", 30))
    for m in members:
        un = m["username"].lower()
        yr = {c: 0 for c in CAL_CODES}
        mo = {c: 0 for c in CAL_CODES}
        leave_wd = 0
        for (u, d), c in marks.items():
            if u != un or c not in yr:
                continue
            yr[c] += 1
            dd = calc.to_date(d)
            if dd and dd.month == month:
                mo[c] += 1
                if CAL_CODES[c][4] and dd.weekday() not in wk and dd not in hol:
                    leave_wd += 1
        ent = m.get("vacation_entitlement") or ent_default
        summary.append(dict(m=m, yr=yr, mo=mo, avail=calc.networkdays(s, e) - leave_wd, ent=ent, bal=ent - yr["V"]))
    return render_template("calendar.html", year=year, month=month, days=days, members=members, marks=marks, hol=hol, wk=wk, summary=summary,
                           MONTHS=MONTHS, view=view, month_wd=calc.networkdays(s, e), today=td,
                           hol_names={calc.to_date(r["hdate"]): r["name"] for r in db.execute("SELECT * FROM holidays")})


@bp.route("/api/calendar", methods=["POST"])
@require("calendar", "edit")
def calendar_set():
    d = request.get_json(force=True)
    un, day, code = d.get("username"), d.get("day"), (d.get("code") or "").upper()
    db = get_db()
    if calc.scope_owner(g.user) and un.lower() != calc.scope_owner(g.user):
        abort(403)
    if code in CAL_CODES:
        db.execute("INSERT OR REPLACE INTO calendar(username, day, code) VALUES (?,?,?)", (un, day, code))
    else:
        db.execute("DELETE FROM calendar WHERE username=? AND day=?", (un, day))
    db.commit()
    return jsonify(ok=True)


# ------------------------------------------------------------------ monthly totals
@bp.route("/monthly", methods=["GET", "POST"])
@require("monthly")
def monthly():
    db = get_db()
    year = int(request.values.get("year") or dt.date.today().year)
    if request.method == "POST":
        if not can("monthly", "edit"):
            abort(403)
        for m in range(1, 13):
            key = f"{year}-{m:02d}"
            v = (request.form.get(f"t_{m}") or "").replace(",", "").strip()
            note = request.form.get(f"n_{m}") or ""
            if v == "":
                db.execute("DELETE FROM monthly_totals WHERE month=?", (key,))
            else:
                try:
                    db.execute("INSERT OR REPLACE INTO monthly_totals(month, total, entered_by, notes, updated_at) VALUES (?,?,?,?,?)",
                               (key, int(float(v)), g.user["username"], note, dt.datetime.now().isoformat(timespec="seconds")))
                except ValueError:
                    flash(f"{MONTHS[m-1]}: invalid number", "danger")
        db.commit()
        audit("monthly_totals", "monthly", year)
        flash(T("Saved."), "success")
        return redirect(url_for("main.monthly", year=year))
    stored = {r["month"]: dict(r) for r in db.execute("SELECT * FROM monthly_totals WHERE month LIKE ?", (f"{year}-%",))}
    gen, cst = calc.load_general(), calc.load_cst()
    rows = []
    for m in range(1, 13):
        s, e = calc.month_range(year, m)
        st = stored.get(f"{year}-{m:02d}", {})
        c = sum(1 for r in cst if calc.in_range(r["_created_d"], s, e))
        rows.append(dict(m=m, name=MONTHS[m - 1], total=st.get("total"), notes=st.get("notes", ""), by=st.get("entered_by", ""),
                         gen=sum(1 for r in gen if calc.in_range(r["_opened_d"], s, e)), cst=c, pct=calc.ratio(c, st.get("total"))))
    return render_template("monthly.html", year=year, rows=rows)


# ------------------------------------------------------------------ tasks hub
def _projects_data():
    db = get_db()
    own = calc.scope_owner(g.user)
    tasks = calc.load_tasks()
    ms = [calc.enrich_milestone(m, tasks) for m in db.execute("SELECT * FROM milestones ORDER BY planned_date")]
    projects = [calc.enrich_project(p, ms, tasks) for p in db.execute("SELECT * FROM projects ORDER BY code")]
    if own:
        tasks = [t for t in tasks if (t.get("assigned_to") or "").lower() == own]
    return projects, ms, tasks


@bp.route("/tasks")
@require("tasks")
def tasks_hub():
    view = request.args.get("view", "tracker")
    projects, ms, tasks = _projects_data()
    pid = request.args.get("project", "")
    if pid:
        tasks = [t for t in tasks if str(t.get("project_id") or "") == pid]
        ms = [m for m in ms if str(m.get("project_id")) == pid]
        projects_v = [p for p in projects if str(p["id"]) == pid]
    else:
        projects_v = projects
    who = request.args.get("who", "")
    if who:
        tasks = [t for t in tasks if (t.get("assigned_to") or "").lower() == who.lower()]
    pname = {p["id"]: p for p in projects}
    mname = {m["id"]: m for m in ms}
    kpi = dict(total=len(tasks), open=sum(1 for t in tasks if t["_delivery"] in ("Open", "Overdue")),
               overdue=sum(1 for t in tasks if t["_delivery"] == "Overdue"),
               done=sum(1 for t in tasks if t.get("status") == "Completed"),
               ontime=calc.ratio(sum(1 for t in tasks if t["_delivery"] == "On Time"), sum(1 for t in tasks if t["_delivery"] in ("On Time", "Late", "Overdue"))),
               ms_total=len(ms), ms_done=sum(1 for m in ms if m["_rag"] == "Done"), ms_late=sum(1 for m in ms if m["_rag"] == "Red"),
               planned=sum(calc.num(t.get("planned_hours")) or 0 for t in tasks), actual=sum(calc.num(t.get("actual_hours")) or 0 for t in tasks))
    # timeline window
    dates = [d for t in tasks for d in (calc.to_date(t.get("start_date")), t["_due_d"]) if d] + \
            [d for m in ms for d in (calc.to_date(m.get("planned_date")), calc.to_date(m.get("forecast_date"))) if d]
    td = dt.date.today()
    t0 = min(dates + [td]) if dates else td - dt.timedelta(days=14)
    t1 = max(dates + [td]) if dates else td + dt.timedelta(days=60)
    t0 = t0 - dt.timedelta(days=t0.weekday() + 1 if t0.weekday() != 6 else 0)
    t1 = t1 + dt.timedelta(days=7)
    span = max(1, (t1 - t0).days)
    weeks = [t0 + dt.timedelta(days=7 * i) for i in range(span // 7 + 1)]
    statuses = calc.list_values("task_status")
    team = [(u["username"], u["full_name"]) for u in calc.team_map().values()]
    return render_template("tasks_hub.html", view=view, projects=projects, projects_v=projects_v, ms=ms, tasks=tasks, pname=pname, mname=mname,
                           tk=kpi, t0=t0, t1=t1, span=span, weeks=weeks, today=td, statuses=statuses, pid=pid, who=who,
                           team=sorted(team, key=lambda x: x[1] or ""))


@bp.route("/api/task/<int:tid>/status", methods=["POST"])
@require("tasks", "edit")
def task_status(tid):
    d = request.get_json(force=True)
    st = d.get("status")
    db = get_db()
    t = db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    if not t or st not in calc.list_values("task_status"):
        abort(400)
    own = calc.scope_owner(g.user)
    if own and (t["assigned_to"] or "").lower() != own:
        abort(403)
    pct = 100 if st == "Completed" else t["pct_complete"]
    comp = t["completion_date"] or (dt.date.today().isoformat() if st == "Completed" else None)
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.execute("UPDATE tasks SET status=?, pct_complete=?, completion_date=?, updated_at=?, updated_by=? WHERE id=?",
               (st, pct, comp, now, g.user["username"], tid))
    db.execute("INSERT INTO task_updates(task_id, ts, username, pct, status, note) VALUES (?,?,?,?,?,?)",
               (tid, now, g.user["username"], pct, st, f"Status changed to {st} (board)"))
    db.commit()
    return jsonify(ok=True)


@bp.route("/task/<int:tid>/update", methods=["POST"])
@require("tasks", "edit")
def task_add_update(tid):
    db = get_db()
    t = db.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
    if not t:
        abort(404)
    note = request.form.get("note", "").strip()
    try:
        pct = int(request.form.get("pct") or t["pct_complete"] or 0)
    except ValueError:
        pct = t["pct_complete"] or 0
    pct = max(0, min(100, pct))
    st = request.form.get("status") or t["status"]
    if pct == 100:
        st = "Completed"
    now = dt.datetime.now()
    comp = t["completion_date"] or (now.date().isoformat() if st == "Completed" else None)
    db.execute("UPDATE tasks SET pct_complete=?, status=?, latest_update=?, update_date=?, completion_date=?, updated_at=?, updated_by=? WHERE id=?",
               (pct, st, note or t["latest_update"], now.date().isoformat(), comp, now.isoformat(timespec="seconds"), g.user["username"], tid))
    db.execute("INSERT INTO task_updates(task_id, ts, username, pct, status, note) VALUES (?,?,?,?,?,?)",
               (tid, now.isoformat(timespec="seconds"), g.user["username"], pct, st, note))
    db.commit()
    flash(T("Saved."), "success")
    return redirect(url_for("crud.edit_view", name="tasks", rid=tid))


# ------------------------------------------------------------------ escalations & notifications
@bp.route("/escalations")
@require("escalations")
def escalations():
    if request.args.get("run"):
        n = run_checks(force=True)
        flash(f"{n} {T('new escalation(s)')}", "info")
        return redirect(url_for("main.escalations"))
    run_checks()
    status = request.args.get("status", "active")
    rows = visible_escalations(g.user, status if status != "all" else None)
    lvl = request.args.get("level")
    if lvl:
        rows = [r for r in rows if str(r["level"]) == lvl]
    return render_template("escalations.html", rows=rows, status=status, level=lvl or "", s=calc.settings())


@bp.route("/api/escalation/<int:eid>/email")
@require("escalations")
def escalation_email(eid):
    r = get_db().execute("SELECT * FROM escalations WHERE id=?", (eid,)).fetchone()
    if not r:
        abort(404)
    own = calc.scope_owner(g.user)
    if own and (r["owner"] or "").lower() != own:
        abort(403)
    return jsonify(render_email(dict(r), request.args.get("lang", g.lang)))


@bp.route("/api/escalation/<int:eid>/status", methods=["POST"])
@require("escalations", "edit")
def escalation_status(eid):
    st = request.get_json(force=True).get("status")
    if st not in ("Open", "Acknowledged", "Email Sent", "Closed"):
        abort(400)
    db = get_db()
    now = dt.datetime.now().isoformat(timespec="seconds")
    db.execute("UPDATE escalations SET status=?, updated_at=?, updated_by=? WHERE id=?", (st, now, g.user["username"], eid))
    if st == "Email Sent":
        db.execute("UPDATE escalations SET email_sent_at=? WHERE id=?", (now, eid))
    if st == "Closed":
        db.execute("UPDATE escalations SET notes='closed by user' WHERE id=?", (eid,))
    db.commit()
    audit("escalation_" + st.lower().replace(" ", "_"), "escalations", eid)
    return jsonify(ok=True)


@bp.route("/api/notifications")
@login_required
def notifications():
    if not can("escalations"):
        return jsonify(count=0, items=[])
    run_checks()
    rows = visible_escalations(g.user, "Open")
    items = [dict(id=r["id"], ref=r["ref"], level=r["level"], entity=r["entity"], owner=calc.emp_name(r["owner"]), wd=r["wd"], reason=r["reason"])
             for r in rows[:15]]
    return jsonify(count=len(rows), items=items, max_id=max([r["id"] for r in rows], default=0))


# ------------------------------------------------------------------ reports
@bp.route("/reports", methods=["GET", "POST"])
@require("reports")
def reports():
    from .reports import REPORTS, build_report
    if request.method == "POST":
        if not can("reports", "export"):
            abort(403)
        kind = request.form.get("kind")
        fmt = request.form.get("fmt", "pdf")
        s, e = calc.to_date(request.form.get("from")), calc.to_date(request.form.get("to"))
        if not s or not e or e < s:
            flash("Please choose a valid period.", "danger")
            return redirect(url_for("main.reports"))
        emp = request.form.get("emp") or None
        own = calc.scope_owner(g.user)
        if own:
            emp = g.user.get("employee")
        bio, fname, mime = build_report(kind, fmt, s, e, emp, request.form.get("project") or None)
        audit("report", "reports", kind, f"{fmt} {s}..{e} {emp or ''}")
        return send_file(bio, as_attachment=True, download_name=fname, mimetype=mime)
    td = dt.date.today()
    team = sorted([(u["username"], u["full_name"]) for u in calc.team_map().values()], key=lambda x: x[1] or "")
    projects = get_db().execute("SELECT id, code, name FROM projects ORDER BY code").fetchall()
    return render_template("reports.html", REPORTS=REPORTS, team=team, projects=projects, d_from=td.replace(day=1).isoformat(), d_to=td.isoformat(),
                           presets=[("This month", td.replace(day=1), td), ("Last month", (td.replace(day=1) - dt.timedelta(days=1)).replace(day=1),
                                                                                  td.replace(day=1) - dt.timedelta(days=1)),
                                    ("This quarter", dt.date(td.year, 3 * ((td.month - 1) // 3) + 1, 1), td),
                                    ("Year to date", dt.date(td.year, 1, 1), td), ("Last year", dt.date(td.year - 1, 1, 1), dt.date(td.year - 1, 12, 31))])


# ------------------------------------------------------------------ shutdown
@bp.route("/shutdown", methods=["POST"])
@login_required
def shutdown():
    audit("shutdown")
    threading.Timer(1.0, lambda: os._exit(0)).start()
    return render_template("error.html", code="", msg="The application has been closed. You can close this browser tab.")


@bp.route("/health")
def health():
    return "ok"


@bp.route("/internal/stop", methods=["POST"])
def internal_stop():
    from .db import data_dir
    try:
        tok = open(os.path.join(data_dir(), "secret.key")).read().strip()[:16]
    except OSError:
        abort(403)
    if request.args.get("t") != tok or request.remote_addr not in ("127.0.0.1", "::1"):
        abort(403)
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return "bye"
