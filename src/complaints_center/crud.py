"""Generic list / form / import / export for every entity in models.ENTITIES."""
import io, csv, datetime as dt
from flask import Blueprint, g, request, render_template, redirect, url_for, flash, abort, send_file
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from .db import get_db
from .models import ENTITIES
from .auth import require, can, audit
from . import calc
from .i18n import translate

bp = Blueprint("crud", __name__)
PAGE = 50


def T(s):
    return translate(s, g.get("lang", "en"))


def ent_or_404(name):
    e = ENTITIES.get(name)
    if not e:
        abort(404)
    return e


def fields_map(e):
    return {f["name"]: f for f in e["fields"]}


def ref_options(target):
    db = get_db()
    if target == "projects":
        return {r["id"]: f'{r["code"]} - {r["name"]}' for r in db.execute("SELECT id, code, name FROM projects ORDER BY code")}
    if target == "milestones":
        return {r["id"]: f'{r["pcode"] or ""} / {r["name"]}' for r in db.execute(
            "SELECT m.id, m.name, p.code AS pcode FROM milestones m LEFT JOIN projects p ON p.id=m.project_id ORDER BY p.code, m.planned_date")}
    if target == "tasks":
        return {r["id"]: f'T-{r["id"]:04d} {r["title"]}' for r in db.execute("SELECT id, title FROM tasks ORDER BY id")}
    return {}


def user_options():
    return [(r["username"], r["full_name"]) for r in get_db().execute("SELECT username, full_name FROM team ORDER BY (status='Inactive'), full_name")]


def options_for(f):
    t = f["type"]
    if t.startswith("select:"):
        return [(v, v) for v in calc.list_values(t.split(":", 1)[1])]
    if t == "user":
        return user_options()
    if t == "yesno":
        return [("Yes", T("Yes")), ("No", T("No"))]
    if t.startswith("ref:"):
        return list(ref_options(t.split(":", 1)[1]).items())
    return None


def normalize(f, v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        if v == "":
            return None
    t = f["type"]
    try:
        if t in ("int",) or t.startswith("ref:"):
            return int(float(v))
        if t == "num":
            return float(v)
    except (TypeError, ValueError):
        return None
    if t == "date":
        d = v if isinstance(v, (dt.date, dt.datetime)) else calc.to_date(v)
        if isinstance(d, dt.datetime):
            d = d.date()
        return d.isoformat() if d else None
    if t == "datetime":
        if isinstance(v, dt.datetime):
            return v.strftime("%Y-%m-%d %H:%M")
        if isinstance(v, dt.date):
            return v.isoformat() + " 00:00"
        s = str(v).replace("T", " ")
        try:
            return dt.datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p", "%d-%b-%Y %H:%M", "%d-%b-%Y"):
                try:
                    return dt.datetime.strptime(s, fmt).strftime("%Y-%m-%d %H:%M")
                except ValueError:
                    pass
            d = calc.to_date(s)
            return (d.isoformat() + " 00:00") if d else None
    if t == "yesno":
        s = str(v).strip().lower()
        return "Yes" if s in ("yes", "y", "1", "true", "نعم") else ("No" if s in ("no", "n", "0", "false", "لا") else None)
    if t == "user":
        s = str(v).strip()
        for u, _n in user_options():
            if u.lower() == s.lower():
                return u
        return s
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


def enrich(name, rows):
    if name == "general":
        return [calc.enrich_general(r) for r in rows]
    if name == "cst":
        return [calc.enrich_cst(r) for r in rows]
    if name == "tasks":
        return [calc.enrich_task(r) for r in rows]
    if name == "meetings":
        return [calc.enrich_meeting(r) for r in rows]
    if name in ("milestones", "projects"):
        db = get_db()
        tasks = [calc.enrich_task(r) for r in db.execute("SELECT * FROM tasks")]
        ms = [calc.enrich_milestone(m, tasks) for m in db.execute("SELECT * FROM milestones")]
        if name == "milestones":
            byid = {m["id"]: m for m in ms}
            return [byid.get(r["id"], dict(r)) for r in rows]
        return [calc.enrich_project(r, ms, tasks) for r in rows]
    return [dict(r) for r in rows]


def scoped_rows(name, e, apply_filters=True, args=None):
    args = args if args is not None else request.args
    db = get_db()
    rows = enrich(name, db.execute(f'SELECT * FROM {e["table"]}').fetchall())
    own = calc.scope_owner(g.user)
    if own and e.get("owner"):
        rows = [r for r in rows if (r.get(e["owner"]) or "").lower() == own]
    if not apply_filters:
        return rows
    fm = fields_map(e)
    q = (args.get("q") or "").strip().lower()
    if q:
        txt = [f["name"] for f in e["fields"]]
        rows = [r for r in rows if any(q in str(r.get(k) or "").lower() for k in txt)]
    for k in e.get("filters", []):
        v = args.get("f_" + k)
        if v:
            if fm[k]["type"].startswith("ref:"):
                rows = [r for r in rows if str(r.get(k) or "") == v]
            else:
                rows = [r for r in rows if (str(r.get(k) or "")).lower() == v.lower()]
    for ck in ("_overall", "_emp", "_sla", "_delivery", "_resolved"):
        v = args.get("f" + ck)
        if v:
            rows = [r for r in rows if r.get(ck) == v]
    df, dtv = calc.to_date(args.get("from")), calc.to_date(args.get("to"))
    if (df or dtv) and e.get("date_field"):
        k = e["date_field"]
        rows = [r for r in rows if (d := calc.to_date(r.get(k))) and (not df or d >= df) and (not dtv or d <= dtv)]
    sort = args.get("sort") or ("id")
    rev = args.get("dir", "desc" if sort == "id" else "asc") == "desc"
    def sk(r):
        v = r.get(sort)
        if v is None or v == "":
            return (1, (0, 0.0))
        return (0, (0, float(v)) if isinstance(v, (int, float)) else (1, str(v).lower()))
    rows.sort(key=sk, reverse=rev)
    if rev:  # keep blanks at the bottom
        rows.sort(key=lambda r: r.get(sort) in (None, ""))
    return rows


def col_defs(e, cols):
    fm = fields_map(e)
    comp = {c[0]: c for c in e.get("computed", [])}
    out = []
    for c in cols:
        if c in fm:
            out.append(dict(name=c, label=fm[c]["ar"] if g.lang == "ar" else fm[c]["en"], type=fm[c]["type"]))
        elif c in comp:
            out.append(dict(name=c, label=comp[c][2] if g.lang == "ar" else comp[c][1], type="computed"))
    return out


def display(e, r, col, refs):
    v = r.get(col["name"])
    t = col["type"]
    if t.startswith("ref:"):
        return refs.get(t.split(":", 1)[1], {}).get(v, "") if v else ""
    if t == "user":
        return calc.emp_name(v) if v else ""
    return v


@bp.route("/e/<name>")
def list_view(name):
    e = ent_or_404(name)

    @require(e["module"], "view")
    def inner():
        rows = scoped_rows(name, e)
        total = len(rows)
        page = max(1, int(request.args.get("page", 1) or 1))
        pages = max(1, (total + PAGE - 1) // PAGE)
        page = min(page, pages)
        rows_p = rows[(page - 1) * PAGE: page * PAGE]
        refs = {t.split(":", 1)[1]: ref_options(t.split(":", 1)[1]) for t in {f["type"] for f in e["fields"]} if t.startswith("ref:")}
        cols = col_defs(e, e["list_cols"])
        fm = fields_map(e)
        filters = [(k, (fm[k]["ar"] if g.lang == "ar" else fm[k]["en"]), options_for(fm[k])) for k in e.get("filters", [])]
        args = request.args.to_dict()
        return render_template("list.html", e=e, name=name, rows=rows_p, cols=cols, total=total, page=page, pages=pages, refs=refs,
                               filters=filters, args=args, display=display)
    return inner()


def form_fields(e):
    out = []
    for i, (sen, sar) in enumerate(e["sections"]):
        fs = [dict(f, options=options_for(f)) for f in e["fields"] if f.get("sec", 0) == i]
        out.append((sar if g.lang == "ar" else sen, fs))
    return out


def save_record(name, e, form, rid=None):
    db = get_db()
    vals = {}
    errors = []
    for f in e["fields"]:
        if f["name"] not in form:
            continue
        v = normalize(f, form.get(f["name"]))
        if f.get("req") and v in (None, ""):
            errors.append(f'{f["ar"] if g.lang == "ar" else f["en"]}: required / مطلوب')
        vals[f["name"]] = v
    own = calc.scope_owner(g.user)
    if own and e.get("owner") and e["owner"] in vals and (vals[e["owner"]] or "").lower() != own:
        errors.append("You can only save records you own.")
    if e.get("key") and vals.get(e["key"]):
        dup = db.execute(f'SELECT id FROM {e["table"]} WHERE "{e["key"]}"=? AND id<>?', (vals[e["key"]], rid or -1)).fetchone()
        if dup:
            errors.append(f'Duplicate {e["key"]}: {vals[e["key"]]} (record #{dup["id"]})')
    if name == "tasks":
        if vals.get("status") == "Completed":
            vals["pct_complete"] = 100
            if not vals.get("completion_date"):
                vals["completion_date"] = dt.date.today().isoformat()
        if vals.get("predecessor_id") and rid and vals["predecessor_id"] == rid:
            errors.append("A task cannot be its own predecessor.")
        if vals.get("parent_id") and rid and vals["parent_id"] == rid:
            errors.append("A task cannot be its own parent.")
    if name == "general" and vals.get("owner") and not vals.get("employee_name"):
        vals["employee_name"] = calc.emp_name(vals["owner"])
    if errors:
        return None, errors
    now, who = dt.datetime.now().isoformat(timespec="seconds"), g.user["username"]
    if rid:
        old = db.execute(f'SELECT * FROM {e["table"]} WHERE id=?', (rid,)).fetchone()
        sets = ", ".join(f'"{k}"=?' for k in vals) + ", updated_at=?, updated_by=?"
        db.execute(f'UPDATE {e["table"]} SET {sets} WHERE id=?', (*vals.values(), now, who, rid))
        changes = [k for k in vals if str(old[k] if old[k] is not None else "") != str(vals[k] if vals[k] is not None else "")]
        audit("update", name, rid, ", ".join(changes))
    else:
        cols = ", ".join(f'"{k}"' for k in vals) + ", created_at, created_by"
        cur = db.execute(f'INSERT INTO {e["table"]} ({cols}) VALUES ({",".join("?" * (len(vals) + 2))})', (*vals.values(), now, who))
        rid = cur.lastrowid
        old = None
        audit("create", name, rid)
    if name == "tasks":
        changed = old is None or any(str(old[k] or "") != str(vals.get(k) or "") for k in ("pct_complete", "status", "latest_update"))
        if changed:
            db.execute("INSERT INTO task_updates(task_id, ts, username, pct, status, note) VALUES (?,?,?,?,?,?)",
                       (rid, now, who, vals.get("pct_complete"), vals.get("status"), vals.get("latest_update")))
    db.commit()
    return rid, []


@bp.route("/e/<name>/new", methods=["GET", "POST"])
@bp.route("/e/<name>/<int:rid>/edit", methods=["GET", "POST"])
def edit_view(name, rid=None):
    e = ent_or_404(name)

    @require(e["module"], "edit" if rid else "add")
    def inner():
        db = get_db()
        rec = {}
        if rid:
            r = db.execute(f'SELECT * FROM {e["table"]} WHERE id=?', (rid,)).fetchone()
            if not r:
                abort(404)
            rec = dict(r)
            own = calc.scope_owner(g.user)
            if own and e.get("owner") and (rec.get(e["owner"]) or "").lower() != own:
                abort(403)
        else:
            for k, v in request.args.items():  # prefill
                if k in fields_map(e):
                    rec[k] = v
            if name == "tasks":
                rec.setdefault("assigned_by", g.user["full_name"] or g.user["username"])
                rec.setdefault("status", "Not Started"); rec.setdefault("pct_complete", 0)
                rec.setdefault("start_date", dt.date.today().isoformat())
            if name == "adjustments":
                rec.setdefault("added_by", g.user["full_name"] or g.user["username"]); rec.setdefault("adj_date", dt.date.today().isoformat())
            if e.get("owner") and calc.scope_owner(g.user):
                rec.setdefault(e["owner"], g.user.get("employee"))
        if request.method == "POST":
            new_id, errors = save_record(name, e, request.form, rid)
            if errors:
                for er in errors:
                    flash(er, "danger")
                rec.update(request.form.to_dict())
            else:
                flash(T("Saved."), "success")
                nxt = request.form.get("_next")
                if nxt and nxt.startswith("/"):
                    return redirect(nxt)
                if request.form.get("_again"):
                    return redirect(url_for("crud.edit_view", name=name))
                return redirect(url_for("crud.list_view", name=name))
        enriched = enrich(name, [rec])[0] if rid else {}
        updates = []
        if name == "tasks" and rid:
            updates = db.execute("SELECT * FROM task_updates WHERE task_id=? ORDER BY ts DESC", (rid,)).fetchall()
        comp = [(c[2] if g.lang == "ar" else c[1], enriched.get(c[0])) for c in e.get("computed", [])] if rid else []
        return render_template("form.html", e=e, name=name, rec=rec, rid=rid, sections=form_fields(e), comp=comp, updates=updates,
                               nxt=request.args.get("next", ""))
    return inner()


@bp.route("/e/<name>/<int:rid>/delete", methods=["POST"])
def delete_view(name, rid):
    e = ent_or_404(name)

    @require(e["module"], "delete")
    def inner():
        db = get_db()
        r = db.execute(f'SELECT * FROM {e["table"]} WHERE id=?', (rid,)).fetchone()
        if r:
            own = calc.scope_owner(g.user)
            if own and e.get("owner") and (r[e["owner"]] or "").lower() != own:
                abort(403)
            db.execute(f'DELETE FROM {e["table"]} WHERE id=?', (rid,))
            if name == "tasks":
                db.execute("DELETE FROM task_updates WHERE task_id=?", (rid,))
            db.commit()
            audit("delete", name, rid, str(dict(r))[:500])
            flash(T("Deleted."), "success")
        nxt = request.form.get("_next")
        return redirect(nxt if nxt and nxt.startswith("/") else url_for("crud.list_view", name=name))
    return inner()


# ------------------------------------------------------------------ export
def write_sheet(ws, headers, rows, widths=None):
    hdr_fill = PatternFill("solid", start_color="4F008C")
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF", name="Arial"); c.fill = hdr_fill
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    for r in rows:
        ws.append([("" if v is None else v) for v in r])
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = (widths or {}).get(i, max(10, min(40, len(str(h)) + 4)))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def export_rows(name, e, rows):
    refs = {t.split(":", 1)[1]: ref_options(t.split(":", 1)[1]) for t in {f["type"] for f in e["fields"]} if t.startswith("ref:")}
    fields = e["fields"]
    comp = e.get("computed", [])
    lab = (lambda f: f["ar"]) if g.lang == "ar" else (lambda f: f["en"])
    headers = ["ID"] + [lab(f) for f in fields] + [(c[2] if g.lang == "ar" else c[1]) for c in comp]
    data = []
    for r in rows:
        line = [r.get("id")]
        for f in fields:
            v = r.get(f["name"])
            if f["type"].startswith("ref:") and v:
                v = refs[f["type"].split(":", 1)[1]].get(v, v)
            line.append(v)
        for c in comp:
            v = r.get(c[0])
            line.append(round(v, 4) if isinstance(v, float) else v)
        data.append(line)
    return headers, data


@bp.route("/e/<name>/export")
def export_view(name):
    e = ent_or_404(name)

    @require(e["module"], "export")
    def inner():
        rows = scoped_rows(name, e)
        headers, data = export_rows(name, e, rows)
        wb = Workbook(); ws = wb.active; ws.title = e["en"][:30]
        write_sheet(ws, headers, data)
        bio = io.BytesIO(); wb.save(bio); bio.seek(0)
        audit("export", name, "", f"{len(rows)} rows")
        return send_file(bio, as_attachment=True, download_name=f'{name}_{dt.date.today():%Y%m%d}.xlsx',
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return inner()


# ------------------------------------------------------------------ import
ALIASES = {"general": {"sr#": "sr_number", "sr": "sr_number", "srnumber": "sr_number", "opendate": "opened", "openeddate": "opened",
                       "resolveddate": "resolution_date", "resolutiondate": "resolution_date", "closeddate": "close_date", "closedate": "close_date",
                       "csat": "csat", "csatscore": "csat", "numberofdays": "number_of_days"},
           "cst": {"cstnumber": "cst_number", "sequence": None, "slaendtoend": None, "slaendtoendworkingdays": None, "typeofcomplaints": "complaint_type",
                   "numberofcomplaintsbeforeescalation": "complaints_before", "operationalsla": "operational_sla"}}


def keyify(s):
    return "".join(ch for ch in str(s or "").lower() if ch.isalnum() or ch == "#")


def read_table(file):
    fn = (file.filename or "").lower()
    if fn.endswith(".csv"):
        text = file.read().decode("utf-8-sig", errors="replace")
        return list(csv.reader(io.StringIO(text)))
    wb = load_workbook(file, read_only=True, data_only=True)
    best = None
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if rows and (best is None or len(rows) > len(best)):
            best = rows if best is None else best
        # prefer sheets named like the entity
    return best or []


def read_table_for(file, e):
    fn = (file.filename or "").lower()
    if fn.endswith(".csv"):
        return read_table(file)
    wb = load_workbook(file, read_only=True, data_only=True)
    want = e["en"].lower()
    sheets = sorted(wb.worksheets, key=lambda ws: 0 if want.split()[0] in ws.title.lower() else 1)
    for ws in sheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True, max_row=20000)]
        if header_index(rows, e) is not None:
            return rows
    return []


def header_map(e, name):
    m = {}
    for f in e["fields"]:
        m[keyify(f["en"])] = f["name"]; m[keyify(f["name"])] = f["name"]; m[keyify(f["ar"])] = f["name"]
    for k, v in ALIASES.get(name, {}).items():
        m[k] = v
    return m


def header_index(rows, e, name=None):
    m = header_map(e, name or "")
    key_label = keyify(next((f["en"] for f in e["fields"] if f["name"] == e.get("key")), "")) if e.get("key") else None
    for i, r in enumerate(rows[:30]):
        ks = [keyify(c) for c in r]
        hits = sum(1 for k in ks if k in m)
        if hits >= 3 and (not key_label or key_label in ks or any(m.get(k) == e.get("key") for k in ks)):
            return i
    return None


@bp.route("/e/<name>/import", methods=["GET", "POST"])
def import_view(name):
    e = ent_or_404(name)

    @require(e["module"], "import")
    def inner():
        result = None
        if request.method == "POST" and request.files.get("file"):
            f = request.files["file"]
            rows = read_table_for(f, e)
            hi = header_index(rows, e, name)
            if hi is None:
                flash("Could not find a header row with the expected column names.", "danger")
                return redirect(request.url)
            m = header_map(e, name)
            cols = [m.get(keyify(c)) for c in rows[hi]]
            fm = fields_map(e)
            db = get_db()
            ins = upd = skip = 0
            errs = []
            now, who = dt.datetime.now().isoformat(timespec="seconds"), g.user["username"]
            mode = request.form.get("mode", "upsert")
            for n, r in enumerate(rows[hi + 1:], start=hi + 2):
                if not any(c not in (None, "") for c in r):
                    continue
                vals = {}
                for c, v in zip(cols, r):
                    if c and c in fm:
                        nv = normalize(fm[c], v)
                        if nv is not None:
                            vals[c] = nv
                if not vals:
                    continue
                if name == "general" and vals.get("owner") and not vals.get("employee_name"):
                    vals["employee_name"] = calc.emp_name(vals["owner"])
                missing = [fm[k]["en"] for k in fm if fm[k].get("req") and not vals.get(k)]
                if missing:
                    skip += 1
                    if len(errs) < 20:
                        errs.append(f"Row {n}: missing {', '.join(missing)}")
                    continue
                existing = None
                if e.get("key") and vals.get(e["key"]):
                    existing = db.execute(f'SELECT id FROM {e["table"]} WHERE "{e["key"]}"=?', (vals[e["key"]],)).fetchone()
                if existing:
                    if mode == "skip":
                        skip += 1
                        continue
                    sets = ", ".join(f'"{k}"=?' for k in vals) + ", updated_at=?, updated_by=?"
                    db.execute(f'UPDATE {e["table"]} SET {sets} WHERE id=?', (*vals.values(), now, who, existing["id"]))
                    upd += 1
                else:
                    cl = ", ".join(f'"{k}"' for k in vals) + ", created_at, created_by"
                    db.execute(f'INSERT INTO {e["table"]} ({cl}) VALUES ({",".join("?" * (len(vals) + 2))})', (*vals.values(), now, who))
                    ins += 1
            db.commit()
            audit("import", name, "", f"inserted {ins}, updated {upd}, skipped {skip}")
            result = dict(ins=ins, upd=upd, skip=skip, errs=errs, mapped=[(rows[hi][i], c) for i, c in enumerate(cols)])
        return render_template("import.html", e=e, name=name, result=result)
    return inner()


@bp.route("/e/<name>/template")
def template_view(name):
    e = ent_or_404(name)

    @require(e["module"], "view")
    def inner():
        wb = Workbook(); ws = wb.active; ws.title = e["en"][:30]
        write_sheet(ws, [f["en"] for f in e["fields"]], [])
        bio = io.BytesIO(); wb.save(bio); bio.seek(0)
        return send_file(bio, as_attachment=True, download_name=f"{name}_import_template.xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return inner()
