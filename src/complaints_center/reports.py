"""Period reports exported to PDF (reportlab) or Excel (openpyxl)."""
import io, os, re, datetime as dt
from flask import g
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.chart import BarChart, LineChart, Reference
from .db import get_db, APP_DIR
from . import calc
from .calc import MONTHS
from .models import KPIS, CAL_CODES

REPORTS = [
    ("summary", "Performance Summary (dashboard)", "ملخص الأداء", False),
    ("general", "General Complaints Register", "سجل الشكاوى العامة", True),
    ("cst", "CST Complaints Register", "سجل شكاوى الهيئة", True),
    ("scorecard", "Employee KPI Scorecard", "بطاقة أداء الموظف", True),
    ("escalations", "Escalations Log", "سجل التصعيدات", True),
    ("tasks", "Tasks & Milestones", "المهام والمراحل", True),
    ("attendance", "Team Attendance (calendar)", "حضور الفريق", True),
    ("meetings", "Meetings & Action Items", "الاجتماعات والإجراءات", False),
]
PURPLE, CORAL, LILAC = "4F008C", "FF375E", "F3EBFA"


# ------------------------------------------------------------------ data blocks
def _months_between(s, e):
    out = []
    m = dt.date(s.year, s.month, 1)
    while m <= e:
        out.append((m.year, m.month))
        m = dt.date(m.year + (m.month // 12), m.month % 12 + 1, 1)
    return out


def build_blocks(kind, s, e, emp=None, project=None):
    un = emp.lower() if emp else None
    who = calc.emp_name(emp) if emp else "All employees"
    B = []
    if kind == "summary":
        d = calc.dashboard(s, e, un, s.year, None)
        c = d["cards"]
        B.append(("kpis", "General Complaints", [("Total complaints", c["total"], "int"), ("Open backlog", c["open"], "int"), ("Resolved", c["resolved"], "int"),
                                                 ("Overall SLA (5 WD)", c["overall_sla"], "pct"), ("Employee SLA (3 WD)", c["emp_sla"], "pct"),
                                                 ("Avg resolution (WD)", c["avg_res"], "num1"), ("Wrong %", c["wrong_pct"], "pct"),
                                                 ("Open past SLA", c["open_past_sla"], "int"), ("Quality pass %", c["quality"], "pct")]))
        B.append(("kpis", "CST Complaints", [("Escalated to CST %", c["esc_pct"], "pct"), ("CST complaints", c["cst"], "int"), ("CST open", c["cst_open"], "int"),
                                             ("CST SLA compliance", c["cst_sla"], "pct"), ("CST avg E2E (WD)", c["cst_e2e"], "num1"),
                                             ("Pre-decision", c["pre"], "int"), ("Pre-decision %", c["pre_pct"], "pct"), ("Decision", c["dec"], "int"),
                                             ("Decision %", c["dec_pct"], "pct"), ("At risk / overdue", c["cst_risk"], "int")]))
        B.append(("kpis", "Customer Experience (CSAT)", [("Responses", c["responses"], "int"), ("Response rate", c["resp_rate"], "pct"),
                                                         ("CSAT average", c["csat"], "num2"), ("Satisfied %", c["sat_pct"], "pct"),
                                                         ("Dissatisfied % of complaints", c["dis_pct_total"], "pct"), ("Dissatisfied customers", c["dis"], "int"),
                                                         ("Net CSAT", c["net_csat"], "pct")]))
        if c["mt_missing"]:
            B.append(("note", f"Escalated to CST % uses the monthly totals entered; {c['mt_missing']} month(s) in this period have no total yet."))
        B.append(("table", "Team Performance", ["Employee", "Complaints", "Open", "Emp SLA %", "Accuracy %", "CSAT", "Quality %", "Escalated",
                                                "CST", "CST SLA %", "Open tasks", "Overdue tasks", "KPI score", "Rating", "Rank"],
                  [[t["name"], t["total"], t["open"], t["emp_sla"], t["accuracy"], t["csat"], t["quality"], t["escalated"], t["cst"], t["cst_sla"],
                    t["open_tasks"], t["overdue_tasks"], t["score"], t["rating"], t.get("rank")] for t in d["team"]],
                  ["txt", "int", "int", "pct", "pct", "num2", "pct", "int", "int", "pct", "int", "int", "pct", "txt", "int"]))
        trend_rows = []
        for (y, m) in _months_between(s, e):
            ms, me = calc.month_range(y, m)
            dm = calc.dashboard(max(ms, s), min(me, e), un, y, None)["cards"]
            trend_rows.append([f"{MONTHS[m-1]} {y}", dm["total"], dm["resolved"], dm["overall_sla"], dm["emp_sla"], dm["wrong_pct"], dm["csat"],
                               dm["quality"], dm["cst"], dm["cst_sla"], dm["esc_pct"], dm["dis_pct_total"]])
        B.append(("table", "Monthly Trend", ["Month", "Complaints", "Resolved", "Overall SLA %", "Emp SLA %", "Wrong %", "CSAT", "Quality %", "CST",
                                             "CST SLA %", "Escalated to CST %", "Dissatisfied %"], trend_rows,
                  ["txt", "int", "int", "pct", "pct", "pct", "num2", "pct", "int", "pct", "pct", "pct"]))
        B.append(("chart", "Monthly volume", [r[0] for r in trend_rows], [("General", [r[1] for r in trend_rows]), ("CST", [r[8] for r in trend_rows])]))
        B.append(("table", "By SR Classification", ["Classification", "General", "Overall SLA %", "Wrong %", "CST"],
                  [[r["name"], r["count"], r["sla"], r["wrong"], r["cst"]] for r in d["by_class"]], ["txt", "int", "pct", "pct", "int"]))
        B.append(("table", "Reasons of Wrong", ["Reason", "Count"], [list(x) for x in d["wrong_reasons"]], ["txt", "int"]))
        B.append(("table", "Open Backlog Aging (working days, current)", ["Bucket", "General open", "CST open"],
                  [[a["bucket"], a["gen"], a["cst"]] for a in d["aging"]], ["txt", "int", "int"]))
        B.append(("table", "CST by Type", ["Type", "Count", "Avg E2E (WD)", "SLA %"], [[r["name"], r["count"], r["e2e"], r["sla"]] for r in d["cst_type"]],
                  ["txt", "int", "num1", "pct"]))
        B.append(("table", "By Customer Segment", ["Segment", "Count"], [list(x) for x in d["by_segment"]], ["txt", "int"]))
        B.append(("table", "By Service Type", ["Service", "General", "CST"], [list(x) for x in d["by_service"]], ["txt", "int", "int"]))
    elif kind == "general":
        rows = [r for r in calc.load_general() if calc.in_range(r["_opened_d"], s, e) and (not un or (r.get("owner") or "").lower() == un)]
        rows.sort(key=lambda r: r.get("opened") or "")
        met = sum(1 for r in rows if r["_overall"] == "Met"); br = sum(1 for r in rows if r["_overall"] == "Breached")
        B.append(("kpis", "Summary", [("Complaints", len(rows), "int"), ("Unresolved", sum(1 for r in rows if r["_resolved"] == "No"), "int"),
                                      ("Overall SLA %", calc.ratio(met, met + br), "pct"), ("Wrong", sum(1 for r in rows if r.get("wrong") == "Yes"), "int"),
                                      ("Escalated to CST", sum(1 for r in rows if r.get("escalated_cst") == "Yes"), "int")]))
        B.append(("table", "General Complaints", ["SR #", "Owner", "Classification", "Service", "Status", "Opened", "Resolved", "WD", "Overall SLA",
                                                  "Emp SLA", "Wrong", "Reason", "CSAT", "QA", "Customer Id", "Description"],
                  [[r.get("sr_number"), calc.emp_name(r.get("owner")), r.get("sr_classification"), r.get("service_type"), r.get("status"),
                    r.get("opened"), r.get("resolution_date"), r["_wd"], r["_overall"], r["_emp"], r.get("wrong"), r.get("reason_wrong"),
                    r.get("csat"), r.get("quality_check"), r.get("customer_id"), (r.get("description") or "")[:150]] for r in rows],
                  ["txt"] * 7 + ["int"] + ["txt"] * 8))
    elif kind == "cst":
        rows = [r for r in calc.load_cst() if calc.in_range(r["_created_d"], s, e) and (not un or (r.get("owner") or "").lower() == un)]
        rows.sort(key=lambda r: r.get("creation_date") or "")
        cm = sum(1 for r in rows if r["_sla"] == "Met"); cb = sum(1 for r in rows if r["_sla"] == "Breached")
        B.append(("kpis", "Summary", [("CST cases", len(rows), "int"), ("Open", sum(1 for r in rows if r["_open"]), "int"),
                                      ("SLA compliance", calc.ratio(cm, cm + cb), "pct"), ("Pre-decision", sum(1 for r in rows if r.get("pre_decision") == "Yes"), "int"),
                                      ("Decision", sum(1 for r in rows if r.get("decision") == "Yes"), "int")]))
        B.append(("table", "CST Complaints", ["CST No.", "Owner", "Type", "Service", "Status", "Created", "Closed", "E2E WD", "Target", "Remaining",
                                              "SLA", "Pre-dec.", "Decision", "Customer", "Reason of escalation"],
                  [[r.get("cst_number"), calc.emp_name(r.get("owner")), r.get("complaint_type"), r.get("service_type"), r.get("status"),
                    r.get("creation_date"), r.get("closure_date"), r["_e2e"], r["_target"], r["_remaining"], r["_sla"], r.get("pre_decision"),
                    r.get("decision"), r.get("customer_name"), (r.get("escalation_reason") or "")[:120]] for r in rows],
                  ["txt"] * 7 + ["int", "int", "int"] + ["txt"] * 5))
    elif kind == "scorecard":
        users = [emp] if emp else [u["username"] for u in sorted(calc.team_map().values(), key=lambda x: x["full_name"] or "") if (u.get("status") or "Active") == "Active"]
        for u in users:
            pf = calc.employee_perf(u, s.year, "Custom", 12, s.isoformat(), e.isoformat())
            B.append(("heading", f"{calc.emp_name(u)} ({u})"))
            B.append(("table", "KPI Scorecard", ["KPI", "Target", "Weight", "Actual", "Achievement", "Weighted", "Adjustment", "Status"],
                      [[r["en"], r["target"], r["weight"], r["actual"], r["ach"], r["weighted"], r["adj"], r["status"]] for r in pf["rows"]] +
                      [["OVERALL SCORE", None, sum(r["weight"] for r in pf["rows"]), None, None, pf["base"], pf["adj"], f'{(pf["score"] or 0)*100:.1f}% - {pf["rating"]}' if pf["score"] is not None else "No data"]],
                      ["txt", "auto", "pct", "auto", "pct", "pct", "pct", "txt"],
                      [r["fmt"] for r in pf["rows"]] + ["pct"]))
            adjs = [r for r in get_db().execute("SELECT * FROM adjustments WHERE lower(username)=?", (u.lower(),))
                    if calc.in_range(calc.to_date(r["adj_date"]), s, e)]
            if adjs:
                B.append(("table", "Score adjustments", ["Date", "KPI", "Type", "Points", "Reason", "By"],
                          [[a["adj_date"], a["kpi"], a["adj_type"], a["points"], a["reason"], a["added_by"]] for a in adjs], ["txt", "txt", "txt", "num1", "txt", "txt"]))
            B.append(("kpis", "Volumes", [("General complaints", pf["actuals"]["_gen_count"], "int"), ("CST complaints", pf["actuals"]["_cst_count"], "int")]))
            B.append(("pagebreak",))
    elif kind == "escalations":
        rows = [dict(r) for r in get_db().execute("SELECT * FROM escalations ORDER BY created_at")]
        rows = [r for r in rows if calc.in_range(calc.to_date(r["created_at"]), s, e) and (not un or (r["owner"] or "").lower() == un)]
        B.append(("kpis", "Summary", [("Escalations", len(rows), "int"), ("Level 1", sum(1 for r in rows if r["level"] == 1), "int"),
                                      ("Level 2", sum(1 for r in rows if r["level"] == 2), "int"),
                                      ("Still open", sum(1 for r in rows if r["status"] != "Closed"), "int"),
                                      ("E-mail sent", sum(1 for r in rows if r["email_sent_at"]), "int")]))
        B.append(("table", "Escalations", ["Raised", "Type", "Reference", "Level", "Owner", "WD", "SLA", "Reason", "Status", "E-mail sent", "Updated by"],
                  [[r["created_at"], r["entity"].upper(), r["ref"], r["level"], calc.emp_name(r["owner"]), r["wd"], r["sla"], r["reason"], r["status"],
                    r["email_sent_at"], r["updated_by"]] for r in rows], ["txt", "txt", "txt", "int", "txt", "int", "int", "txt", "txt", "txt", "txt"]))
    elif kind == "tasks":
        db = get_db()
        tasks = calc.load_tasks()
        ms = [calc.enrich_milestone(m, tasks) for m in db.execute("SELECT * FROM milestones")]
        prj = [calc.enrich_project(p, ms, tasks) for p in db.execute("SELECT * FROM projects")]
        if project:
            prj = [p for p in prj if str(p["id"]) == str(project)]
            ms = [m for m in ms if str(m["project_id"]) == str(project)]
            tasks = [t for t in tasks if str(t.get("project_id") or "") == str(project)]
        if un:
            tasks = [t for t in tasks if (t.get("assigned_to") or "").lower() == un]
        in_p = lambda t: (t["_due_d"] and s <= t["_due_d"] <= e) or (t["_delivery"] in ("Open", "Overdue") and t["_due_d"] and t["_due_d"] <= e)
        T = [t for t in tasks if in_p(t)]
        pn = {p["id"]: p["code"] for p in prj}
        mn = {m["id"]: m["name"] for m in ms}
        B.append(("kpis", "Summary", [("Tasks", len(T), "int"), ("Completed", sum(1 for t in T if t.get("status") == "Completed"), "int"),
                                      ("Overdue", sum(1 for t in T if t["_delivery"] == "Overdue"), "int"),
                                      ("On-time rate", calc.ratio(sum(1 for t in T if t["_delivery"] == "On Time"), sum(1 for t in T if t["_delivery"] in ("On Time", "Late", "Overdue"))), "pct"),
                                      ("Planned hrs", sum(calc.num(t.get("planned_hours")) or 0 for t in T), "num1"),
                                      ("Actual hrs", sum(calc.num(t.get("actual_hours")) or 0 for t in T), "num1")]))
        B.append(("table", "Projects", ["Code", "Project", "Manager", "Start", "End", "Status", "% Complete", "Health", "Milestones", "Overdue tasks"],
                  [[p["code"], p["name"], calc.emp_name(p.get("owner")), p.get("start_date"), p.get("end_date"), p.get("status"), p["_progress"], p["_health"],
                    p["_ms_count"], p["_overdue"]] for p in prj], ["txt"] * 6 + ["pct", "txt", "int", "int"]))
        B.append(("table", "Milestone Tracker", ["Project", "Milestone", "Owner", "Planned", "Forecast", "Actual", "Status", "% Complete", "Variance (days)", "RAG"],
                  [[pn.get(m["project_id"], ""), m["name"], calc.emp_name(m.get("owner")), m.get("planned_date"), m.get("forecast_date"), m.get("actual_date"),
                    m.get("status"), m["_progress"], m["_variance"], m["_rag"]] for m in ms], ["txt"] * 7 + ["pct", "int", "txt"]))
        B.append(("table", "Tasks", ["ID", "Task", "Project", "Milestone", "Assigned to", "Priority", "Status", "Start", "Due", "%", "Planned h", "Actual h",
                                     "Delivery", "Days overdue", "Latest update"],
                  [[t["_wbs"], t.get("title"), pn.get(t.get("project_id"), ""), mn.get(t.get("milestone_id"), ""), calc.emp_name(t.get("assigned_to")),
                    t.get("priority"), t.get("status"), t.get("start_date"), t.get("due_date"), (calc.num(t.get("pct_complete")) or 0) / 100,
                    t.get("planned_hours"), t.get("actual_hours"), t["_delivery"], t["_overdue_days"], (t.get("latest_update") or "")[:100]] for t in T],
                  ["txt"] * 9 + ["pct", "num1", "num1", "txt", "int", "txt"]))
    elif kind == "attendance":
        db = get_db()
        marks = [dict(r) for r in db.execute("SELECT * FROM calendar")]
        members = [dict(r) for r in db.execute("SELECT * FROM team WHERE coalesce(status,'Active')='Active' ORDER BY full_name")]
        if un:
            members = [m for m in members if m["username"].lower() == un]
        wk, hol = calc.weekend(), calc.holidays()
        nwd = calc.networkdays(s, e)
        rows = []
        for m in members:
            mm = [x for x in marks if x["username"].lower() == m["username"].lower() and calc.in_range(calc.to_date(x["day"]), s, e)]
            cnt = {c: sum(1 for x in mm if x["code"] == c) for c in CAL_CODES}
            leave_wd = sum(1 for x in mm if CAL_CODES.get(x["code"], ("", "", "", "", False))[4] and (d := calc.to_date(x["day"])).weekday() not in wk and d not in hol)
            rows.append([m["full_name"], m["username"]] + [cnt[c] for c in CAL_CODES] + [nwd, nwd - leave_wd])
        B.append(("table", "Attendance summary", ["Member", "Username"] + [f"{c} - {v[0]}" for c, v in CAL_CODES.items()] + ["Working days", "Available days"],
                  rows, ["txt", "txt"] + ["int"] * (len(CAL_CODES) + 2)))
        det = sorted([x for x in marks if calc.in_range(calc.to_date(x["day"]), s, e) and (not un or x["username"].lower() == un)], key=lambda x: (x["day"], x["username"]))
        B.append(("table", "Marked days", ["Date", "Member", "Code", "Meaning"],
                  [[x["day"], calc.emp_name(x["username"]), x["code"], CAL_CODES.get(x["code"], ("",))[0]] for x in det], ["txt"] * 4))
    elif kind == "meetings":
        rows = [calc.enrich_meeting(r) for r in get_db().execute("SELECT * FROM meetings ORDER BY meeting_date")]
        rows = [r for r in rows if calc.in_range(calc.to_date(r.get("meeting_date")), s, e)]
        B.append(("kpis", "Summary", [("Meeting items", len(rows), "int"), ("Open actions", sum(1 for r in rows if r.get("action_item") and r.get("action_status") != "Done"), "int"),
                                      ("Overdue actions", sum(1 for r in rows if r["_overdue"] == "Yes"), "int")]))
        B.append(("table", "Meetings & Actions", ["Date", "Type", "Agenda", "Discussion / Updates", "Decisions", "Action", "Owner", "Due", "Status", "Overdue"],
                  [[r.get("meeting_date"), r.get("meeting_type"), r.get("agenda"), r.get("discussion"), r.get("decisions"), r.get("action_item"),
                    calc.emp_name(r.get("action_owner")), r.get("action_due"), r.get("action_status"), r["_overdue"]] for r in rows], ["txt"] * 10))
    title = next(t for k, t, *_ in REPORTS if k == kind)
    return title, who, B


# ------------------------------------------------------------------ Excel
def fmt_excel(f):
    return {"pct": "0.0%", "num1": "0.0", "num2": "0.00", "int": "#,##0"}.get(f)


def to_excel(title, who, s, e, blocks):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    thin = Side(style="thin", color="D9D9D9")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    hf = PatternFill("solid", start_color=PURPLE)
    ws["A1"] = title; ws["A1"].font = Font(bold=True, size=16, color=PURPLE, name="Arial")
    ws["A2"] = f"Period: {s:%d-%b-%Y} to {e:%d-%b-%Y}   |   {who}   |   Generated {dt.datetime.now():%d-%b-%Y %H:%M}"
    ws["A2"].font = Font(italic=True, size=9, color="808080", name="Arial")
    row = 4
    cur = ws
    widths = {}

    def put_table(sheet, r0, name, headers, rows, fmts, rowfmts=None):
        sheet.cell(row=r0, column=1, value=name).font = Font(bold=True, size=12, color=PURPLE, name="Arial")
        r0 += 1
        for j, h in enumerate(headers, 1):
            c = sheet.cell(row=r0, column=j, value=h)
            c.font = Font(bold=True, color="FFFFFF", name="Arial", size=10); c.fill = hf; c.border = border
            c.alignment = Alignment(wrap_text=True, horizontal="center", vertical="center")
            key = (sheet.title, j)
            widths[key] = max(widths.get(key, 10), min(45, len(str(h)) + 3))
        for i, rr in enumerate(rows):
            r0 += 1
            for j, v in enumerate(rr, 1):
                c = sheet.cell(row=r0, column=j, value=v)
                c.font = Font(name="Arial", size=10); c.border = border
                f = fmts[j - 1] if j - 1 < len(fmts) else "txt"
                if f == "auto" and rowfmts:
                    f = "pct" if rowfmts[i] == "pct" else "num2"
                nf = fmt_excel(f)
                if nf and isinstance(v, (int, float)):
                    c.number_format = nf
                if i % 2:
                    c.fill = PatternFill("solid", start_color=LILAC)
                key = (sheet.title, j)
                widths[key] = max(widths.get(key, 10), min(45, len(str(v or "")) + 2))
        return r0 + 2

    for b in blocks:
        if b[0] == "kpis":
            cur.cell(row=row, column=1, value=b[1]).font = Font(bold=True, size=12, color=PURPLE, name="Arial")
            row += 1
            for j, (lbl, v, f) in enumerate(b[2]):
                c1 = cur.cell(row=row, column=1 + j, value=lbl)
                c1.font = Font(bold=True, color="FFFFFF", size=9, name="Arial"); c1.fill = PatternFill("solid", start_color=CORAL)
                c1.alignment = Alignment(wrap_text=True, horizontal="center")
                c2 = cur.cell(row=row + 1, column=1 + j, value=v)
                c2.font = Font(bold=True, size=14, color=PURPLE, name="Arial"); c2.alignment = Alignment(horizontal="center")
                c2.fill = PatternFill("solid", start_color=LILAC)
                if fmt_excel(f):
                    c2.number_format = fmt_excel(f)
                widths[(cur.title, 1 + j)] = max(widths.get((cur.title, 1 + j), 10), 16)
            cur.row_dimensions[row].height = 28
            row += 3
        elif b[0] == "note":
            cur.cell(row=row, column=1, value=b[1]).font = Font(italic=True, size=9, color="C00000", name="Arial")
            row += 2
        elif b[0] == "heading":
            cur.cell(row=row, column=1, value=b[1]).font = Font(bold=True, size=14, color=CORAL, name="Arial")
            row += 2
        elif b[0] == "table":
            name, headers, rows, fmts = b[1], b[2], b[3], b[4]
            rowfmts = b[5] if len(b) > 5 else None
            if len(rows) > 40 and kind_sheet_ok(wb):
                sh = wb.create_sheet(re.sub(r"[\\/*?:\[\]]", "", name)[:30])
                put_table(sh, 1, name, headers, rows, fmts, rowfmts)
                sh.freeze_panes = "A3"
                sh.auto_filter.ref = f"A2:{sh.cell(row=2, column=len(headers)).column_letter}{len(rows) + 2}"
                cur.cell(row=row, column=1, value=f"{name}: {len(rows)} rows - see sheet '{sh.title}'").font = Font(italic=True, name="Arial", size=9)
                row += 2
            else:
                row = put_table(cur, row, name, headers, rows, fmts, rowfmts)
        elif b[0] == "chart":
            _, name, labels, series = b
            sh = wb.create_sheet("Chart data")
            sh.append(["Month"] + [s_[0] for s_ in series])
            for i, l in enumerate(labels):
                sh.append([l] + [s_[1][i] for s_ in series])
            ch = BarChart(); ch.type = "col"; ch.title = name; ch.height = 7.5; ch.width = 18
            ch.add_data(Reference(sh, min_col=2, max_col=1 + len(series), min_row=1, max_row=len(labels) + 1), titles_from_data=True)
            ch.set_categories(Reference(sh, min_col=1, min_row=2, max_row=len(labels) + 1))
            for k, srs in enumerate(ch.series):
                srs.graphicalProperties.solidFill = [PURPLE, CORAL][k % 2]
            ch.x_axis.delete = False; ch.y_axis.delete = False; ch.legend.position = "b"
            cur.add_chart(ch, f"A{row}")
            row += 17
    for (sheet, col), w in widths.items():
        wb[sheet].column_dimensions[wb[sheet].cell(row=1, column=col).column_letter].width = w
    bio = io.BytesIO(); wb.save(bio); bio.seek(0)
    return bio


def kind_sheet_ok(wb):
    return True


# ------------------------------------------------------------------ PDF
_AR = re.compile(r"[\u0600-\u06FF]")


def _font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if "CCFont" in pdfmetrics.getRegisteredFontNames():
        return "CCFont", "CCFontB"
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    cands = [(os.path.join(win, "arial.ttf"), os.path.join(win, "arialbd.ttf")), (os.path.join(win, "tahoma.ttf"), os.path.join(win, "tahomabd.ttf")),
             (os.path.join(APP_DIR, "fonts", "DejaVuSans.ttf"), os.path.join(APP_DIR, "fonts", "DejaVuSans-Bold.ttf"))]
    for reg, bold in cands:
        if os.path.exists(reg):
            pdfmetrics.registerFont(TTFont("CCFont", reg))
            pdfmetrics.registerFont(TTFont("CCFontB", bold if os.path.exists(bold) else reg))
            return "CCFont", "CCFontB"
    return "Helvetica", "Helvetica-Bold"


def shape(text):
    s = "" if text is None else str(text)
    if _AR.search(s):
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
            rs = arabic_reshaper.ArabicReshaper(configuration={"delete_harakat": True, "support_ligatures": False})
            return get_display(rs.reshape(s))
        except Exception:
            return s
    return s


def fmt_pdf(v, f):
    if v is None or v == "":
        return "–" if f in ("pct", "num1", "num2", "int") else ""
    try:
        if f == "pct":
            return f"{float(v) * 100:.1f}%"
        if f == "num1":
            return f"{float(v):,.1f}"
        if f == "num2":
            return f"{float(v):,.2f}"
        if f == "int":
            return f"{float(v):,.0f}"
    except (TypeError, ValueError):
        return str(v)
    s = str(v)
    if re.match(r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?", s):
        try:
            d = dt.datetime.fromisoformat(s[:16])
            return d.strftime("%d-%b-%Y %H:%M") if (d.hour or d.minute) else d.strftime("%d-%b-%Y")
        except ValueError:
            pass
    return s


def to_pdf(title, who, s, e, blocks):
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak, KeepTogether
    from reportlab.graphics.shapes import Drawing
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.charts.legends import Legend
    fn, fb = _font()
    P, C, L = colors.HexColor("#" + PURPLE), colors.HexColor("#" + CORAL), colors.HexColor("#" + LILAC)
    st_cell = ParagraphStyle("c", fontName=fn, fontSize=6.8, leading=8.2)
    st_h = ParagraphStyle("h", fontName=fb, fontSize=12, textColor=P, spaceBefore=6, spaceAfter=4)
    st_h2 = ParagraphStyle("h2", fontName=fb, fontSize=14, textColor=C, spaceBefore=4, spaceAfter=4)
    st_note = ParagraphStyle("n", fontName=fn, fontSize=8, textColor=colors.HexColor("#C00000"))
    bio = io.BytesIO()
    pw, ph = landscape(A4)
    app_name = calc.settings().get("app_name", "Complaints Center")

    def deco(canv, doc):
        canv.saveState()
        canv.setFillColor(P); canv.rect(0, ph - 22 * mm, pw, 22 * mm, fill=1, stroke=0)
        canv.setFillColor(C); canv.rect(0, ph - 23.5 * mm, pw, 1.5 * mm, fill=1, stroke=0)
        canv.setFillColor(colors.white); canv.setFont(fb, 16); canv.drawString(12 * mm, ph - 12 * mm, shape(title))
        canv.setFont(fn, 9)
        canv.drawString(12 * mm, ph - 18 * mm, shape(f"{app_name}  |  Period: {s:%d-%b-%Y} to {e:%d-%b-%Y}  |  {who}"))
        canv.setFillColor(colors.grey); canv.setFont(fn, 7)
        canv.drawString(12 * mm, 7 * mm, f"Generated {dt.datetime.now():%d-%b-%Y %H:%M}")
        canv.drawRightString(pw - 12 * mm, 7 * mm, f"Page {doc.page}")
        canv.restoreState()

    doc = SimpleDocTemplate(bio, pagesize=landscape(A4), leftMargin=10 * mm, rightMargin=10 * mm, topMargin=28 * mm, bottomMargin=13 * mm,
                            title=title, author=app_name)
    story = []
    avail = pw - 20 * mm
    for b in blocks:
        if b[0] == "kpis":
            items = b[2]
            n = len(items)
            per = min(n, 7)
            rows_l, rows_v = [], []
            for i in range(0, n, per):
                chunk = items[i:i + per] + [("", None, "txt")] * (per - len(items[i:i + per]))
                rows_l.append([Paragraph(shape(l), ParagraphStyle("k", fontName=fb, fontSize=7.5, textColor=colors.white, alignment=1, leading=9)) for l, _v, _f in chunk])
                rows_v.append([fmt_pdf(v, f) if l else "" for l, v, f in chunk])
            data = []
            for a, bb in zip(rows_l, rows_v):
                data += [a, bb]
            t = Table(data, colWidths=[avail / per] * per)
            sty = [("FONTNAME", (0, 0), (-1, -1), fb), ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                   ("BOX", (0, 0), (-1, -1), 0.5, colors.white), ("INNERGRID", (0, 0), (-1, -1), 1.5, colors.white)]
            for i in range(0, len(data), 2):
                sty += [("BACKGROUND", (0, i), (-1, i), C), ("BACKGROUND", (0, i + 1), (-1, i + 1), L), ("FONTSIZE", (0, i + 1), (-1, i + 1), 14),
                        ("TEXTCOLOR", (0, i + 1), (-1, i + 1), P), ("TOPPADDING", (0, i + 1), (-1, i + 1), 5), ("BOTTOMPADDING", (0, i + 1), (-1, i + 1), 7)]
            t.setStyle(TableStyle(sty))
            story += [KeepTogether([Paragraph(shape(b[1]), st_h), t]), Spacer(1, 4 * mm)]
        elif b[0] == "note":
            story += [Paragraph(shape(b[1]), st_note), Spacer(1, 2 * mm)]
        elif b[0] == "heading":
            story += [Paragraph(shape(b[1]), st_h2)]
        elif b[0] == "pagebreak":
            story.append(PageBreak())
        elif b[0] == "table":
            name, headers, rows, fmts = b[1], b[2], b[3], b[4]
            rowfmts = b[5] if len(b) > 5 else None
            hdr = [Paragraph(shape(h), ParagraphStyle("th", fontName=fb, fontSize=7, textColor=colors.white, leading=8.5)) for h in headers]
            body = []
            for i, r in enumerate(rows):
                line = []
                for j, v in enumerate(r):
                    f = fmts[j] if j < len(fmts) else "txt"
                    if f == "auto" and rowfmts:
                        f = "pct" if rowfmts[i] == "pct" else "num2"
                    line.append(Paragraph(shape(fmt_pdf(v, f)).replace("&", "&amp;").replace("<", "&lt;"), st_cell))
                body.append(line)
            if not body:
                body = [[Paragraph("No records in this period.", st_cell)] + [""] * (len(headers) - 1)]
            # column widths: never narrower than the longest header word / short values, long text gets the rest
            def vlen(j):
                f = fmts[j] if j < len(fmts) else "txt"
                return max([0] + [len(fmt_pdf(r[j], f if f != "auto" else "num2")) for r in rows[:300]])
            lens = []
            for j in range(len(headers)):
                word = max(len(w) for w in str(headers[j]).split()) if str(headers[j]).split() else 3
                lens.append(max(word + 1, min(vlen(j), 38), 5))
            need = [l * 4.4 + 9 for l in lens]
            if sum(need) > avail:
                fixed = [i for i, l in enumerate(lens) if l <= 11]
                flex = [i for i in range(len(lens)) if i not in fixed]
                room = avail - sum(need[i] for i in fixed)
                fl_tot = sum(need[i] for i in flex) or 1
                for i in flex:
                    need[i] = max(30, need[i] * room / fl_tot)
                k = avail / sum(need)
                if k < 1:
                    need = [w * k for w in need]
            else:
                extra = (avail - sum(need)) / len(need)
                need = [w + extra for w in need]
            cw = need
            t = Table([hdr] + body, colWidths=cw, repeatRows=1)
            t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), P), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, L]), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9D9D9")),
                                   ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
            story += [Paragraph(shape(name) + (f"  <font size=8 color='#808080'>({len(rows)} rows)</font>" if len(rows) > 10 else ""), st_h), t, Spacer(1, 5 * mm)]
        elif b[0] == "chart":
            _, name, labels, series = b
            dr = Drawing(avail, 60 * mm)
            bc = VerticalBarChart()
            bc.x, bc.y, bc.width, bc.height = 15 * mm, 10 * mm, avail - 60 * mm, 45 * mm
            bc.data = [[v or 0 for v in s_[1]] for s_ in series]
            bc.categoryAxis.categoryNames = labels
            bc.categoryAxis.labels.fontName = fn; bc.categoryAxis.labels.fontSize = 7
            bc.valueAxis.labels.fontName = fn; bc.valueAxis.labels.fontSize = 7; bc.valueAxis.valueMin = 0
            for k in range(len(series)):
                bc.bars[k].fillColor = [P, C][k % 2]; bc.bars[k].strokeColor = None
            dr.add(bc)
            lg = Legend(); lg.x, lg.y = avail - 40 * mm, 45 * mm; lg.fontName = fn; lg.fontSize = 8
            lg.colorNamePairs = [([P, C][k % 2], s_[0]) for k, s_ in enumerate(series)]
            dr.add(lg)
            story += [KeepTogether([Paragraph(shape(name), st_h), dr]), Spacer(1, 4 * mm)]
    if story and isinstance(story[-1], PageBreak):
        story.pop()
    doc.build(story, onFirstPage=deco, onLaterPages=deco)
    bio.seek(0)
    return bio


def build_report(kind, fmt, s, e, emp=None, project=None):
    title, who, blocks = build_blocks(kind, s, e, emp, project)
    base = f"{kind}_report_{s:%Y%m%d}_{e:%Y%m%d}" + (f"_{emp}" if emp else "")
    if fmt == "xlsx":
        return to_excel(title, who, s, e, blocks), base + ".xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return to_pdf(title, who, s, e, blocks), base + ".pdf", "application/pdf"
