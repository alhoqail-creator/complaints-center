"""Business calculations: working days, SLA, KPIs, dashboard metrics."""
import datetime as dt
from collections import Counter, defaultdict
from flask import g
from .db import get_db
from .models import KPIS

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PERIODS = ["Month", "Q1", "Q2", "Q3", "Q4", "H1", "H2", "YTD", "Full Year", "Custom"]


# ---------------------------------------------------------------- settings & lookups
def settings():
    if "settings" not in g:
        g.settings = {r["key"]: r["value"] for r in get_db().execute("SELECT key, value FROM settings")}
    return g.settings


def sf(key, default=0.0):
    try:
        return float(settings().get(key, default))
    except (TypeError, ValueError):
        return default


def list_values(key):
    return [r["value"] for r in get_db().execute("SELECT value FROM lists WHERE list_key=? ORDER BY sort, id", (key,))]


def holidays():
    if "holidays" not in g:
        hs = set()
        for r in get_db().execute("SELECT hdate FROM holidays"):
            d = to_date(r["hdate"])
            if d:
                hs.add(d)
        g.holidays = hs
    return g.holidays


def weekend():
    if "weekend" not in g:
        try:
            g.weekend = {int(x) for x in settings().get("weekend", "4,5").split(",") if x.strip() != ""}
        except ValueError:
            g.weekend = {4, 5}
    return g.weekend


def team_map():
    if "team_map" not in g:
        g.team_map = {r["username"].lower(): dict(r) for r in get_db().execute("SELECT * FROM team")}
    return g.team_map


def emp_name(u):
    if not u:
        return ""
    t = team_map().get(str(u).lower())
    return t["full_name"] if t else u


# ---------------------------------------------------------------- dates
def to_date(v):
    if v in (None, ""):
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    try:
        return dt.datetime.fromisoformat(s.replace("/", "-") if s[:4].isdigit() else s).date()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d-%m-%Y %H:%M", "%d-%m-%Y", "%d-%b-%Y %H:%M", "%d-%b-%Y",
                "%d %b %Y", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def today():
    return dt.date.today()


def networkdays(d1, d2):
    """Working days in [d1, d2] inclusive (Excel NETWORKDAYS.INTL with the configured weekend and holidays)."""
    if not d1 or not d2 or d2 < d1:
        return 0
    wk, hol = weekend(), holidays()
    total = (d2 - d1).days + 1
    full_weeks, rem = divmod(total, 7)
    n = full_weeks * (7 - len(wk))
    d = d1 + dt.timedelta(days=full_weeks * 7)
    for _ in range(rem):
        if d.weekday() not in wk:
            n += 1
        d += dt.timedelta(days=1)
    n -= sum(1 for h in hol if d1 <= h <= d2 and h.weekday() not in wk)
    return n


def workdays(d1, d2):
    """Elapsed working days = NETWORKDAYS - 1 (same day = 0, never negative), as in the Excel version."""
    if not d1 or not d2 or d2 <= d1:
        return 0
    return max(0, networkdays(d1, d2) - 1)


def period_range(year, period, month=12, dfrom=None, dto=None):
    year = int(year)
    m = int(month)
    if period == "Custom" and dfrom and dto:
        return to_date(dfrom), to_date(dto)
    if period == "Month":
        s = dt.date(year, m, 1)
    elif period in ("Q1", "Q2", "Q3", "Q4"):
        q = int(period[1]); s = dt.date(year, 3 * q - 2, 1); m = 3 * q
    elif period == "H1":
        s = dt.date(year, 1, 1); m = 6
    elif period == "H2":
        s = dt.date(year, 7, 1); m = 12
    elif period == "Full Year":
        s = dt.date(year, 1, 1); m = 12
    else:  # YTD
        s = dt.date(year, 1, 1)
    e = (dt.date(year + (m // 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    return s, e


def month_range(year, m):
    s = dt.date(year, m, 1)
    e = dt.date(year + (m // 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    return s, e


# ---------------------------------------------------------------- enrichment
def closed_statuses():
    if "closed_st" not in g:
        g.closed_st = {v.lower() for v in list_values("closed_status")}
    return g.closed_st


def num(v):
    try:
        if v in (None, ""):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def enrich_general(r):
    r = dict(r)
    od, rd, cd = to_date(r.get("opened")), to_date(r.get("resolution_date")), to_date(r.get("close_date"))
    resolved = bool(rd or cd or (str(r.get("status") or "").lower() in closed_statuses()))
    wd = None
    if od:
        if rd:
            wd = workdays(od, rd)
        elif cd:
            wd = workdays(od, cd)
        elif resolved:
            wd = num(r.get("number_of_days"))
        else:
            wd = workdays(od, today())
    ov, em = sf("gen_sla_overall", 5), sf("gen_sla_employee", 3)

    def status(lim):
        if wd is None:
            return ""
        if not resolved:
            return "Breached (Open)" if wd > lim else "Within SLA (Open)"
        return "Met" if wd <= lim else "Breached"
    r.update(_opened_d=od, _resolved="Yes" if resolved else "No", _wd=wd, _rc=workdays(rd, cd) if (rd and cd) else None,
             _overall=status(ov), _emp=status(em), _csat=num(r.get("csat")))
    return r


def enrich_cst(r):
    r = dict(r)
    cd, xd = to_date(r.get("creation_date")), to_date(r.get("closure_date"))
    e2e = workdays(cd, xd or today()) if cd else None
    target = (num(r.get("operational_sla")) or sf("cst_sla_default", 15)) + (num(r.get("allowance")) or 0)
    st = ""
    if e2e is not None:
        if xd:
            st = "Met" if e2e <= target else "Breached"
        else:
            st = "Breached (Open)" if e2e > target else "Within SLA (Open)"
    r.update(_created_d=cd, _e2e=e2e, _target=target, _remaining=(target - e2e) if (e2e is not None and not xd) else None, _sla=st,
             _open=not xd)
    return r


def enrich_task(r):
    r = dict(r)
    due, comp = to_date(r.get("due_date")), to_date(r.get("completion_date"))
    st = r.get("status") or ""
    if comp:
        delivery = "On Time" if (not due or comp <= due) else "Late"
        od = max(0, (comp - due).days) if due else 0
    elif st == "Cancelled":
        delivery, od = "Cancelled", 0
    elif st == "Completed":
        delivery, od = "On Time", 0
    elif due and today() > due:
        delivery, od = "Overdue", (today() - due).days
    else:
        delivery, od = "Open", 0
    ph, ah = num(r.get("planned_hours")), num(r.get("actual_hours"))
    r.update(_due_d=due, _delivery=delivery, _overdue_days=od, _remaining_hrs=(max(0, ph - (ah or 0)) if ph is not None else None),
             _wbs=f"T-{r['id']:04d}" if r.get("id") else "")
    return r


def enrich_meeting(r):
    r = dict(r)
    due = to_date(r.get("action_due"))
    r["_overdue"] = "Yes" if (r.get("action_item") and due and today() > due and (r.get("action_status") or "") != "Done") else ("No" if r.get("action_item") else "")
    return r


def milestone_progress(ms, tasks):
    ts = [t for t in tasks if t.get("milestone_id") == ms["id"] and (t.get("status") or "") != "Cancelled"]
    if ts:
        w = [(num(t.get("planned_hours")) or 1) for t in ts]
        p = sum(wi * ((num(t.get("pct_complete")) or (100 if t.get("status") == "Completed" else 0)) / 100) for wi, t in zip(w, ts)) / sum(w)
    else:
        p = (num(ms.get("progress_manual")) or (100 if ms.get("status") == "Completed" else 0)) / 100
    return min(1.0, p)


def enrich_milestone(ms, tasks):
    ms = dict(ms)
    ms["_progress"] = milestone_progress(ms, tasks)
    pdate, fdate, adate = to_date(ms.get("planned_date")), to_date(ms.get("forecast_date")), to_date(ms.get("actual_date"))
    ref = adate or fdate
    ms["_variance"] = (ref - pdate).days if (ref and pdate) else None
    rag = "Green"
    if ms.get("status") == "Completed" or adate:
        rag = "Done"
    elif ms.get("status") in ("At Risk",) or (ms["_variance"] or 0) > 0:
        rag = "Amber"
    if ms.get("status") == "Missed" or (pdate and not adate and today() > pdate):
        rag = "Red"
    ms["_rag"] = rag
    ms["_task_count"] = sum(1 for t in tasks if t.get("milestone_id") == ms["id"])
    return ms


def enrich_project(p, milestones, tasks):
    p = dict(p)
    ms = [m for m in milestones if m.get("project_id") == p["id"]]
    ts = [t for t in tasks if t.get("project_id") == p["id"] and (t.get("status") or "") != "Cancelled"]
    if ts:
        w = [(num(t.get("planned_hours")) or 1) for t in ts]
        p["_progress"] = sum(wi * ((num(t.get("pct_complete")) or (100 if t.get("status") == "Completed" else 0)) / 100) for wi, t in zip(w, ts)) / sum(w)
    elif ms:
        p["_progress"] = sum(m["_progress"] for m in ms) / len(ms)
    else:
        p["_progress"] = 1.0 if p.get("status") == "Completed" else 0.0
    rags = [m["_rag"] for m in ms]
    overdue = sum(1 for t in ts if t["_delivery"] == "Overdue")
    p["_health"] = "Red" if ("Red" in rags or overdue > 2) else ("Amber" if ("Amber" in rags or overdue) else "Green")
    if p.get("status") == "Completed":
        p["_health"] = "Done"
    p["_ms_count"], p["_task_count"], p["_overdue"] = len(ms), len(ts), overdue
    return p


# ---------------------------------------------------------------- data access
def scope_owner(user):
    """Return employee username to restrict to, or None for all."""
    if user and user.get("scope") == "own":
        return (user.get("employee") or "__none__").lower()
    return None


def load_general(owner=None):
    rows = [enrich_general(r) for r in get_db().execute("SELECT * FROM general")]
    if owner:
        rows = [r for r in rows if (r.get("owner") or "").lower() == owner]
    return rows


def load_cst(owner=None):
    rows = [enrich_cst(r) for r in get_db().execute("SELECT * FROM cst")]
    if owner:
        rows = [r for r in rows if (r.get("owner") or "").lower() == owner]
    return rows


def load_tasks(owner=None):
    rows = [enrich_task(r) for r in get_db().execute("SELECT * FROM tasks")]
    if owner:
        rows = [r for r in rows if (r.get("assigned_to") or "").lower() == owner]
    return rows


def in_range(d, s, e):
    return d is not None and s <= d <= e


def ratio(a, b):
    return (a / b) if b else None


def avg(vals):
    vals = [v for v in vals if v is not None]
    return (sum(vals) / len(vals)) if vals else None


# ---------------------------------------------------------------- KPI engine
def kpi_actuals(gen, cst, tasks, s, e, emp=None):
    """gen/cst/tasks: enriched rows. emp: username (lower) or None."""
    f = lambda r, k: (emp is None or (r.get(k) or "").lower() == emp)
    G = [r for r in gen if f(r, "owner") and in_range(r["_opened_d"], s, e)]
    C = [r for r in cst if f(r, "owner") and in_range(r["_created_d"], s, e)]
    T = [r for r in tasks if f(r, "assigned_to") and in_range(r["_due_d"], s, e)]
    met = sum(1 for r in G if r["_emp"] == "Met"); br = sum(1 for r in G if r["_emp"] == "Breached")
    ps = sum(1 for r in G if r.get("quality_check") == "Pass"); fl = sum(1 for r in G if r.get("quality_check") == "Fail")
    cm = sum(1 for r in C if r["_sla"] == "Met"); cb = sum(1 for r in C if r["_sla"] == "Breached")
    on = sum(1 for r in T if r["_delivery"] == "On Time"); bad = sum(1 for r in T if r["_delivery"] in ("Late", "Overdue"))
    return {
        "emp_sla": ratio(met, met + br),
        "accuracy": (1 - sum(1 for r in G if r.get("wrong") == "Yes") / len(G)) if G else None,
        "csat": avg([r["_csat"] for r in G]),
        "quality": ratio(ps, ps + fl),
        "cst_sla": ratio(cm, cm + cb),
        "tasks": ratio(on, on + bad),
        "_gen_count": len(G), "_cst_count": len(C),
    }


def kpi_targets(username=None):
    db = get_db()
    base = {r["kpi"]: (r["target"], r["weight"]) for r in db.execute("SELECT * FROM kpi_targets WHERE username='*'")}
    if username:
        for r in db.execute("SELECT * FROM kpi_targets WHERE username=?", (username,)):
            base[r["kpi"]] = (r["target"], r["weight"])
    return base


def adjustments_sum(username, s, e, kpi=None):
    tot = 0.0
    for r in get_db().execute("SELECT * FROM adjustments WHERE lower(username)=?", ((username or "").lower(),)):
        d = to_date(r["adj_date"])
        if d and s <= d <= e and (kpi is None or r["kpi"] == kpi):
            p = abs(num(r["points"]) or 0)
            tot += -p if r["adj_type"] == "Deduct" else p
    return tot / 100


def kpi_score(actuals, targets, adj=0.0):
    cap = sf("kpi_cap", 1.2)
    num_, den = 0.0, 0.0
    for k, *_ in KPIS:
        a = actuals.get(k)
        t, w = targets.get(k, (None, 0))
        if a is None or not t:
            continue
        num_ += min(a / t, cap) * w
        den += w
    return (num_ / den + adj) if den else None


def rating(score):
    if score is None:
        return ""
    if score >= sf("rating_exceeds", 1.0):
        return "Exceeds"
    if score >= sf("rating_meets", 0.9):
        return "Meets"
    if score >= sf("rating_partial", 0.75):
        return "Partially Meets"
    return "Below"


# ---------------------------------------------------------------- dashboard
def monthly_total(s, e):
    tot, missing = 0, 0
    m = dt.date(s.year, s.month, 1)
    rows = {r["month"]: r["total"] for r in get_db().execute("SELECT * FROM monthly_totals")}
    while m <= e:
        key = f"{m.year}-{m.month:02d}"
        if rows.get(key) is None:
            missing += 1
        else:
            tot += rows[key]
        m = dt.date(m.year + (m.month // 12), m.month % 12 + 1, 1)
    return tot, missing


def dashboard(s, e, emp=None, year=None, scope=None):
    """emp: username filter (lower) or None. scope: owner restriction from privileges."""
    emp = emp or scope
    gen_all, cst_all, tasks_all = load_general(scope), load_cst(scope), load_tasks(scope)
    fe = lambda r, k: emp is None or (r.get(k) or "").lower() == emp
    G = [r for r in gen_all if fe(r, "owner") and in_range(r["_opened_d"], s, e)]
    C = [r for r in cst_all if fe(r, "owner") and in_range(r["_created_d"], s, e)]
    T = [r for r in tasks_all if fe(r, "assigned_to")]
    total = len(G)
    open_ = sum(1 for r in G if r["_resolved"] == "No")
    met = sum(1 for r in G if r["_overall"] == "Met"); br = sum(1 for r in G if r["_overall"] == "Breached")
    a = kpi_actuals(gen_all, cst_all, tasks_all, s, e, emp)
    responses = [r["_csat"] for r in G if r["_csat"]]
    sat_t, dis_t = sf("csat_satisfied", 4), sf("csat_dissatisfied", 2)
    sat = sum(1 for v in responses if v >= sat_t); dis = sum(1 for v in responses if v <= dis_t)
    mt_tot, mt_missing = monthly_total(s, e)
    cst_n = len(C)
    pre = sum(1 for r in C if r.get("pre_decision") == "Yes"); dec = sum(1 for r in C if r.get("decision") == "Yes")
    cards = {
        "total": total, "open": open_, "resolved": total - open_, "overall_sla": ratio(met, met + br), "emp_sla": a["emp_sla"],
        "avg_res": avg([r["_wd"] for r in G if r["_resolved"] == "Yes"]),
        "wrong_pct": ratio(sum(1 for r in G if r.get("wrong") == "Yes"), total),
        "open_past_sla": sum(1 for r in G if r["_overall"] == "Breached (Open)"), "quality": a["quality"],
        "esc_pct": ratio(cst_n, mt_tot), "mt_total": mt_tot, "mt_missing": mt_missing, "cst": cst_n,
        "cst_open": sum(1 for r in C if r["_open"]), "cst_with": sum(1 for r in C if r.get("status") == "With CST"),
        "cst_sla": a["cst_sla"], "cst_e2e": avg([r["_e2e"] for r in C if not r["_open"]]),
        "pre": pre, "pre_pct": ratio(pre, cst_n), "dec": dec, "dec_pct": ratio(dec, cst_n),
        "cst_risk": sum(1 for r in C if r["_remaining"] is not None and r["_remaining"] <= 2),
        "cst_overdue": sum(1 for r in C if r["_remaining"] is not None and r["_remaining"] < 0),
        "responses": len(responses), "resp_rate": ratio(len(responses), total - open_), "csat": a["csat"],
        "sat_pct": ratio(sat, len(responses)), "sat": sat, "dis": dis, "dis_pct_total": ratio(dis, total), "dis_pct_resp": ratio(dis, len(responses)),
        "net_csat": (ratio(sat, len(responses)) - ratio(dis, len(responses))) if responses else None,
        "overdue_tasks": sum(1 for r in T if r["_delivery"] == "Overdue"),
    }
    # team table
    team = []
    targets = kpi_targets()
    for u in sorted(team_map().values(), key=lambda x: x["full_name"] or ""):
        if (u.get("status") or "Active") != "Active":
            continue
        un = u["username"].lower()
        if scope and un != scope:
            continue
        au = kpi_actuals(gen_all, cst_all, tasks_all, s, e, un)
        Gu = [r for r in G if (r.get("owner") or "").lower() == un] if emp is None else [r for r in gen_all if (r.get("owner") or "").lower() == un and in_range(r["_opened_d"], s, e)]
        Tu = [r for r in tasks_all if (r.get("assigned_to") or "").lower() == un]
        sc = kpi_score(au, kpi_targets(u["username"]), adjustments_sum(un, s, e))
        team.append(dict(username=u["username"], name=u["full_name"], total=len(Gu), open=sum(1 for r in Gu if r["_resolved"] == "No"),
                         emp_sla=au["emp_sla"], accuracy=au["accuracy"], csat=au["csat"], quality=au["quality"],
                         escalated=sum(1 for r in Gu if r.get("escalated_cst") == "Yes"), cst=au["_cst_count"], cst_sla=au["cst_sla"],
                         open_tasks=sum(1 for r in Tu if r["_delivery"] in ("Open", "Overdue")),
                         overdue_tasks=sum(1 for r in Tu if r["_delivery"] == "Overdue"), task_rate=au["tasks"], score=sc, rating=rating(sc)))
    ranked = sorted([t for t in team if t["score"] is not None], key=lambda t: -t["score"])
    for i, t in enumerate(ranked):
        t["rank"] = i + 1
    # monthly trend for the year
    y = year or s.year
    trend = []
    for m in range(1, 13):
        ms, me = month_range(y, m)
        Gm = [r for r in gen_all if fe(r, "owner") and in_range(r["_opened_d"], ms, me)]
        Cm = [r for r in cst_all if fe(r, "owner") and in_range(r["_created_d"], ms, me)]
        om = sum(1 for r in Gm if r["_overall"] == "Met"); ob = sum(1 for r in Gm if r["_overall"] == "Breached")
        am = kpi_actuals(gen_all, cst_all, tasks_all, ms, me, emp)
        tot_m, miss_m = monthly_total(ms, me)
        trend.append(dict(month=MONTHS[m - 1], total=len(Gm), resolved=sum(1 for r in Gm if r["_resolved"] == "Yes"),
                          overall_sla=ratio(om, om + ob), emp_sla=am["emp_sla"],
                          wrong=ratio(sum(1 for r in Gm if r.get("wrong") == "Yes"), len(Gm)), csat=am["csat"], quality=am["quality"],
                          escalated=sum(1 for r in Gm if r.get("escalated_cst") == "Yes"), cst=len(Cm), cst_sla=am["cst_sla"],
                          cst_e2e=avg([r["_e2e"] for r in Cm if not r["_open"]]), backlog=sum(1 for r in Gm if r["_resolved"] == "No"),
                          mt_total=None if miss_m else tot_m, esc_pct=None if miss_m else ratio(len(Cm), tot_m)))
    # breakdowns
    def count_by(rows, key, values):
        c = Counter((r.get(key) or "") for r in rows)
        out = [(v, c.get(v, 0)) for v in values]
        others = sum(n for k, n in c.items() if k not in values and k)
        if others:
            out.append(("Other", others))
        return out
    wrong_rows = [r for r in G if r.get("wrong") == "Yes"]
    by_class = []
    for v in list_values("sr_class"):
        rows = [r for r in G if (r.get("sr_classification") or "") == v]
        m_ = sum(1 for r in rows if r["_overall"] == "Met"); b_ = sum(1 for r in rows if r["_overall"] == "Breached")
        by_class.append(dict(name=v, count=len(rows), sla=ratio(m_, m_ + b_), wrong=ratio(sum(1 for r in rows if r.get("wrong") == "Yes"), len(rows)),
                             cst=sum(1 for r in C if (r.get("complaint_type") or "") == v)))
    cst_type = []
    for v in list_values("sr_class"):
        rows = [r for r in C if (r.get("complaint_type") or "") == v]
        m_ = sum(1 for r in rows if r["_sla"] == "Met"); b_ = sum(1 for r in rows if r["_sla"] == "Breached")
        cst_type.append(dict(name=v, count=len(rows), e2e=avg([r["_e2e"] for r in rows if not r["_open"]]), sla=ratio(m_, m_ + b_)))
    buckets = [("0-3", 0, 3), ("4-5", 4, 5), ("6-10", 6, 10), ("11-20", 11, 20), ("> 20", 21, 10 ** 6)]
    gen_open = [r for r in gen_all if fe(r, "owner") and r["_resolved"] == "No" and r["_wd"] is not None]
    cst_open = [r for r in cst_all if fe(r, "owner") and r["_open"] and r["_e2e"] is not None]
    aging = [dict(bucket=b, gen=sum(1 for r in gen_open if lo <= r["_wd"] <= hi), cst=sum(1 for r in cst_open if lo <= r["_e2e"] <= hi)) for b, lo, hi in buckets]
    csat_dist = [(k, sum(1 for v in responses if round(v) == k)) for k in range(int(sf("csat_max", 5)), 0, -1)]
    cust_counts = Counter((r.get("customer_id") or "") for r in gen_all if r.get("customer_id"))
    signals = {
        "repeat_customers": sum(1 for k, n in cust_counts.items() if n > 1),
        "esc_no_cst": sum(1 for r in G if r.get("escalated_cst") == "Yes" and not r.get("cst_number")),
        "wrong_no_reason": sum(1 for r in wrong_rows if not r.get("reason_wrong")),
        "low_csat": sum(1 for v in responses if v <= dis_t),
        "open_past_sla": sum(1 for r in gen_open if r["_overall"] == "Breached (Open)"),
    }
    task_status = Counter((r.get("status") or "") for r in T)
    db = get_db()
    meet = [enrich_meeting(r) for r in db.execute("SELECT * FROM meetings")]
    nxt = sorted(d for d in (to_date(r.get("next_meeting")) for r in meet) if d and d >= today())
    meetings = dict(next=nxt[0] if nxt else None, items=sum(1 for r in meet if in_range(to_date(r.get("meeting_date")), s, e)),
                    open_actions=sum(1 for r in meet if r.get("action_item") and r.get("action_status") != "Done"),
                    overdue_actions=sum(1 for r in meet if r["_overdue"] == "Yes"))
    qc = Counter((r.get("quality_check") or "") for r in G)
    return dict(cards=cards, team=team, trend=trend,
                wrong_reasons=count_by(wrong_rows, "reason_wrong", list_values("wrong_reason")),
                by_class=by_class, by_segment=count_by(G, "customer_segment", list_values("segment")),
                by_area=count_by(G, "area", list_values("area")),
                by_service=[(v, sum(1 for r in G if r.get("service_type") == v), sum(1 for r in C if r.get("service_type") == v)) for v in list_values("service_type")],
                cst_type=cst_type,
                cst_stage=[("With CST", cards["cst_with"]), ("Internal Resolution", sum(1 for r in C if r.get("status") == "Internal Resolution")),
                           ("Pre-decision received", pre), ("Decision received", dec),
                           ("Breached SLA (closed)", sum(1 for r in C if r["_sla"] == "Breached")),
                           ("Breached SLA (open)", sum(1 for r in C if r["_sla"] == "Breached (Open)"))],
                aging=aging, csat_dist=csat_dist, signals=signals, task_status=[(k, task_status.get(k, 0)) for k in list_values("task_status")],
                meetings=meetings, quality=[(k, qc.get(k, 0)) for k in list_values("quality")])


def employee_perf(username, year, period, month, dfrom=None, dto=None):
    un = username.lower()
    gen_all, cst_all, tasks_all = load_general(), load_cst(), load_tasks()
    s, e = period_range(year, period, month, dfrom, dto)
    targets = kpi_targets(username)
    a = kpi_actuals(gen_all, cst_all, tasks_all, s, e, un)
    rows = []
    cap = sf("kpi_cap", 1.2)
    for k, en, ar, t0, w0, fmt in KPIS:
        t, w = targets.get(k, (t0, w0))
        act = a.get(k)
        ach = min(act / t, cap) if (act is not None and t) else None
        name_for_adj = {"emp_sla": "Employee SLA Compliance %", "accuracy": "Accuracy %", "csat": "CSAT Average", "quality": "Quality Check Pass %",
                        "cst_sla": "CST SLA Compliance %", "tasks": "Task On-Time Completion %"}[k]
        adj = adjustments_sum(un, s, e, name_for_adj)
        rows.append(dict(key=k, en=en, ar=ar, fmt=fmt, target=t, weight=w, actual=act, ach=ach, weighted=(ach * w) if ach is not None else None,
                         adj=adj, status="No data" if act is None else ("On target" if act >= t else "Below target")))
    total_adj = adjustments_sum(un, s, e)
    score = kpi_score(a, targets, total_adj)
    base = kpi_score(a, targets, 0)
    # period matrix
    cols = [(MONTHS[m - 1], *month_range(int(year), m)) for m in range(1, 13)]
    cols += [(f"Q{q}", *period_range(year, f"Q{q}")) for q in range(1, 5)]
    cols += [("H1", *period_range(year, "H1")), ("H2", *period_range(year, "H2")), ("YTD", *period_range(year, "YTD", month))]
    matrix = []
    for lbl, ps, pe in cols:
        ap = kpi_actuals(gen_all, cst_all, tasks_all, ps, pe, un)
        matrix.append(dict(label=lbl, a=ap, score=kpi_score(ap, targets, adjustments_sum(un, ps, pe))))
    return dict(s=s, e=e, rows=rows, score=score, base=base, adj=total_adj, rating=rating(score), matrix=matrix,
                gen=sorted([r for r in gen_all if (r.get("owner") or "").lower() == un], key=lambda r: r.get("opened") or "", reverse=True),
                cst=sorted([r for r in cst_all if (r.get("owner") or "").lower() == un], key=lambda r: r.get("creation_date") or "", reverse=True),
                tasks=sorted([r for r in tasks_all if (r.get("assigned_to") or "").lower() == un], key=lambda r: r["id"], reverse=True), actuals=a)
