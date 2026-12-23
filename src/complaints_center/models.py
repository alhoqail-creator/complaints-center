"""Field specifications for every data entity (drives forms, lists, import/export and the DB schema)."""

# Field tuple: (name, label_en, label_ar, type, opts)
# types: text, textarea, int, num, date, datetime, yesno, select:<list_key>, user, ref:<entity>, email
F = lambda name, en, ar, typ="text", **o: dict(name=name, en=en, ar=ar, type=typ, **o)

ENTITIES = {
    "general": dict(
        table="general", en="General Complaints", ar="الشكاوى العامة", module="general", owner="owner", key="sr_number",
        date_field="opened", icon="chat-left-text",
        sections=[("CRM data", "بيانات النظام"), ("Team tracking", "متابعة الفريق")],
        fields=[
            F("number_of_days", "Number of days", "عدد الأيام", "num", sec=0),
            F("met", "Met", "ملتزم", sec=0),
            F("owner", "Owner", "المالك", "user", sec=0, req=True),
            F("employee_name", "Employee Name", "اسم الموظف", sec=0),
            F("sr_classification", "SR Classification", "تصنيف الطلب", "select:sr_class", sec=0),
            F("sr_number", "SR #", "رقم الطلب", sec=0, req=True),
            F("service_type", "Service Type", "نوع الخدمة", "select:service_type", sec=0),
            F("product", "Product", "المنتج", sec=0),
            F("contact_number", "Contact number", "رقم التواصل", sec=0),
            F("status", "Status", "الحالة", "select:gen_status", sec=0),
            F("customer_id", "Customer Id", "رقم العميل", sec=0),
            F("account", "Account", "الحساب", sec=0),
            F("customer_segment", "Customer Segment", "شريحة العميل", "select:segment", sec=0),
            F("opened", "Opened", "تاريخ الفتح", "datetime", sec=0, req=True),
            F("area", "Area", "المنطقة", "select:area", sec=0),
            F("sub_area", "Sub Area", "المنطقة الفرعية", sec=0),
            F("description", "Description", "الوصف", "textarea", sec=0),
            F("resolution_date", "Resolution Date", "تاريخ الحل", "datetime", sec=0),
            F("close_date", "Close Date", "تاريخ الإغلاق", "datetime", sec=0),
            F("escalated_cst", "Escalated to CST", "مصعدة للهيئة", "yesno", sec=1),
            F("cst_number", "CST Number", "رقم الهيئة", sec=1),
            F("wrong", "Wrong", "خاطئة", "yesno", sec=1),
            F("reason_wrong", "Reason of Wrong", "سبب الخطأ", "select:wrong_reason", sec=1),
            F("csat", "CSAT Score", "تقييم رضا العميل", sec=1),
            F("verbatim", "Verbatim", "تعليق العميل", "textarea", sec=1),
            F("quality_check", "Quality Check", "فحص الجودة", "select:quality", sec=1),
        ],
        list_cols=["sr_number", "owner", "sr_classification", "status", "opened", "resolution_date", "_wd", "_overall", "_emp", "wrong", "csat"],
        computed=[("_resolved", "Resolved?", "تم الحل؟"), ("_wd", "WD Open→Resolve", "أيام العمل للحل"),
                  ("_rc", "WD Resolve→Close", "أيام الحل للإغلاق"), ("_overall", "Overall SLA (5 WD)", "اتفاقية الخدمة العامة"),
                  ("_emp", "Employee SLA (3 WD)", "اتفاقية خدمة الموظف")],
        filters=["owner", "sr_classification", "service_type", "customer_segment", "wrong", "quality_check"],
    ),
    "cst": dict(
        table="cst", en="CST Complaints", ar="شكاوى الهيئة", module="cst", owner="owner", key="cst_number",
        date_field="creation_date", icon="building-exclamation",
        sections=[("Case", "الحالة"), ("Customer & service", "العميل والخدمة"), ("Escalation details", "تفاصيل التصعيد")],
        fields=[
            F("cst_number", "CST Number", "رقم الهيئة", sec=0, req=True),
            F("owner", "Owner", "المالك", "user", sec=0, req=True),
            F("creation_date", "Creation Date", "تاريخ الإنشاء", "date", sec=0, req=True),
            F("closure_date", "Closure Date", "تاريخ الإغلاق", "date", sec=0),
            F("operational_sla", "Operational SLA (WD)", "اتفاقية الخدمة التشغيلية", "int", sec=0),
            F("allowance", "Number of Allowance", "عدد أيام المهلة", "int", sec=0),
            F("pre_decision", "Pre-decision", "قرار مبدئي", "yesno", sec=0),
            F("pre_decision_date", "Pre-decision Date", "تاريخ القرار المبدئي", "date", sec=0),
            F("decision", "Decision", "القرار", "yesno", sec=0),
            F("decision_date", "Decision Date", "تاريخ القرار", "date", sec=0),
            F("status", "Status", "الحالة", "select:cst_status", sec=0),
            F("customer_name", "Customer Name", "اسم العميل", sec=1),
            F("customer_id", "Customer ID", "رقم العميل", sec=1),
            F("complaint_type", "Type of Complaints", "نوع الشكوى", "select:sr_class", sec=1),
            F("service_type", "Service Type", "نوع الخدمة", "select:service_type", sec=1),
            F("product", "Product", "المنتج", sec=1),
            F("service_number", "Service Number", "رقم الخدمة", sec=1),
            F("olo_name", "OLO Name", "اسم المشغل الآخر", sec=1),
            F("internal_sr_cst", "Internal SR from CST", "الطلب الداخلي من الهيئة", sec=2),
            F("internal_sr", "Internal SR", "الطلب الداخلي", sec=2),
            F("complaints_before", "Number of Complaints Before Escalation", "عدد الشكاوى قبل التصعيد", "int", sec=2),
            F("financial", "Financial", "مالية", "int", sec=2),
            F("assurance", "Assurance", "ضمان الخدمة", "int", sec=2),
            F("general", "General", "عامة", "int", sec=2),
            F("delivery", "Delivery", "توصيل", "int", sec=2),
            F("cst_type", "CST Type", "نوع الهيئة", sec=2),
            F("cst_sub_type", "CST Sub Type", "النوع الفرعي", sec=2),
            F("escalation_reason", "Reason of Escalation", "سبب التصعيد", "textarea", sec=2),
            F("customer_requirements", "Customer Requirements", "متطلبات العميل", "textarea", sec=2),
        ],
        list_cols=["cst_number", "owner", "complaint_type", "status", "creation_date", "closure_date", "_e2e", "_remaining", "_sla", "pre_decision", "decision"],
        computed=[("_e2e", "SLA End to End (WD)", "المدة الكاملة (أيام عمل)"), ("_target", "SLA Target (WD)", "المستهدف"),
                  ("_remaining", "Remaining WD", "المتبقي"), ("_sla", "CST SLA Status", "حالة الاتفاقية")],
        filters=["owner", "complaint_type", "status", "service_type", "pre_decision", "decision"],
    ),
    "team": dict(
        table="team", en="Team", ar="الفريق", module="team", owner=None, key="username", icon="people",
        sections=[("Employee", "الموظف")],
        fields=[
            F("username", "Username (CRM owner)", "اسم المستخدم", sec=0, req=True),
            F("full_name", "Full Name", "الاسم الكامل", sec=0, req=True),
            F("role_title", "Role / Title", "المسمى الوظيفي", sec=0),
            F("shift", "Shift / Team", "الوردية", sec=0),
            F("email", "Email", "البريد الإلكتروني", "email", sec=0),
            F("phone", "Phone", "الجوال", sec=0),
            F("start_date", "Start Date", "تاريخ المباشرة", "date", sec=0),
            F("vacation_entitlement", "Annual Vacation Entitlement", "رصيد الإجازة السنوي", "int", sec=0),
            F("status", "Status", "الحالة", "select:emp_status", sec=0),
        ],
        list_cols=["username", "full_name", "role_title", "shift", "email", "status"],
        computed=[], filters=["status"],
    ),
    "meetings": dict(
        table="meetings", en="Meetings", ar="الاجتماعات", module="meetings", owner="action_owner", key=None,
        date_field="meeting_date", icon="calendar-event",
        sections=[("Meeting", "الاجتماع"), ("Action item", "الإجراء المطلوب")],
        fields=[
            F("meeting_date", "Meeting Date", "تاريخ الاجتماع", "date", sec=0, req=True),
            F("meeting_time", "Time", "الوقت", sec=0),
            F("meeting_type", "Meeting Type", "نوع الاجتماع", "select:meeting_type", sec=0),
            F("chair", "Chair", "رئيس الاجتماع", sec=0),
            F("attendees", "Attendees", "الحضور", "textarea", sec=0),
            F("agenda", "Agenda", "جدول الأعمال", "textarea", sec=0),
            F("discussion", "Discussion / Updates", "النقاش والمستجدات", "textarea", sec=0),
            F("decisions", "Decisions", "القرارات", "textarea", sec=0),
            F("action_item", "Action Item", "الإجراء", "textarea", sec=1),
            F("action_owner", "Action Owner", "المسؤول", "user", sec=1),
            F("action_due", "Action Due Date", "تاريخ الاستحقاق", "date", sec=1),
            F("action_status", "Action Status", "حالة الإجراء", "select:action_status", sec=1),
            F("next_meeting", "Next Meeting Date", "الاجتماع القادم", "date", sec=1),
        ],
        list_cols=["meeting_date", "meeting_type", "agenda", "action_item", "action_owner", "action_due", "action_status", "_overdue"],
        computed=[("_overdue", "Action Overdue?", "إجراء متأخر؟")], filters=["meeting_type", "action_owner", "action_status"],
    ),
    "projects": dict(
        table="projects", en="Projects", ar="المشاريع", module="tasks", owner="owner", key="code", date_field="start_date", icon="kanban",
        sections=[("Project", "المشروع")],
        fields=[
            F("code", "Project Code", "رمز المشروع", sec=0, req=True),
            F("name", "Project Name", "اسم المشروع", sec=0, req=True),
            F("description", "Description / Objective", "الوصف والهدف", "textarea", sec=0),
            F("owner", "Project Manager", "مدير المشروع", "user", sec=0),
            F("sponsor", "Sponsor", "الراعي", sec=0),
            F("start_date", "Start Date", "تاريخ البدء", "date", sec=0),
            F("end_date", "Target End Date", "تاريخ الانتهاء المستهدف", "date", sec=0),
            F("status", "Status", "الحالة", "select:project_status", sec=0),
            F("priority", "Priority", "الأولوية", "select:priority", sec=0),
        ],
        list_cols=["code", "name", "owner", "start_date", "end_date", "status", "_progress", "_health"],
        computed=[("_progress", "% Complete", "نسبة الإنجاز"), ("_health", "Health", "الحالة العامة")], filters=["status", "owner"],
    ),
    "milestones": dict(
        table="milestones", en="Milestones", ar="المراحل الرئيسية", module="tasks", owner="owner", key=None, date_field="planned_date", icon="flag",
        sections=[("Milestone", "المرحلة")],
        fields=[
            F("project_id", "Project", "المشروع", "ref:projects", sec=0, req=True),
            F("name", "Milestone", "المرحلة", sec=0, req=True),
            F("description", "Description / Deliverable", "الوصف والمخرج", "textarea", sec=0),
            F("owner", "Owner", "المسؤول", "user", sec=0),
            F("planned_date", "Planned (Baseline) Date", "التاريخ المخطط", "date", sec=0),
            F("forecast_date", "Forecast Date", "التاريخ المتوقع", "date", sec=0),
            F("actual_date", "Actual Completion Date", "تاريخ الإنجاز الفعلي", "date", sec=0),
            F("status", "Status", "الحالة", "select:milestone_status", sec=0),
            F("progress_manual", "% Complete (if no tasks)", "نسبة الإنجاز (يدوي)", "int", sec=0),
            F("notes", "Notes", "ملاحظات", "textarea", sec=0),
        ],
        list_cols=["project_id", "name", "owner", "planned_date", "forecast_date", "actual_date", "status", "_progress", "_variance"],
        computed=[("_progress", "% Complete", "نسبة الإنجاز"), ("_variance", "Schedule Variance (days)", "الانحراف (أيام)")],
        filters=["project_id", "status", "owner"],
    ),
    "tasks": dict(
        table="tasks", en="Tasks", ar="المهام", module="tasks", owner="assigned_to", key=None, date_field="due_date", icon="list-check",
        sections=[("Task", "المهمة"), ("Schedule & effort", "الجدول والجهد"), ("Progress", "التقدم")],
        fields=[
            F("title", "Task Title", "عنوان المهمة", sec=0, req=True),
            F("description", "Description", "الوصف", "textarea", sec=0),
            F("project_id", "Project", "المشروع", "ref:projects", sec=0),
            F("milestone_id", "Milestone", "المرحلة", "ref:milestones", sec=0),
            F("parent_id", "Parent Task (WBS)", "المهمة الرئيسية", "ref:tasks", sec=0),
            F("category", "Category", "التصنيف", "select:task_category", sec=0),
            F("assigned_to", "Assigned To", "مسندة إلى", "user", sec=0, req=True),
            F("assigned_by", "Assigned By", "أسندها", sec=0),
            F("priority", "Priority", "الأولوية", "select:priority", sec=0),
            F("related_ref", "Related Complaint / CST No.", "الشكوى المرتبطة", sec=0),
            F("deliverable", "Deliverable", "المخرج", sec=0),
            F("start_date", "Start Date", "تاريخ البدء", "date", sec=1),
            F("due_date", "Due Date", "تاريخ الاستحقاق", "date", sec=1, req=True),
            F("planned_hours", "Planned Effort (hrs)", "الجهد المخطط (ساعة)", "num", sec=1),
            F("actual_hours", "Actual Effort (hrs)", "الجهد الفعلي (ساعة)", "num", sec=1),
            F("predecessor_id", "Predecessor", "المهمة السابقة", "ref:tasks", sec=1),
            F("status", "Status", "الحالة", "select:task_status", sec=2),
            F("pct_complete", "% Complete", "نسبة الإنجاز", "int", sec=2),
            F("completion_date", "Completion Date", "تاريخ الإنجاز", "date", sec=2),
            F("latest_update", "Latest Update", "آخر تحديث", "textarea", sec=2),
            F("next_step", "Next Step", "الخطوة التالية", sec=2),
            F("update_date", "Update Date", "تاريخ التحديث", "date", sec=2),
        ],
        list_cols=["_wbs", "title", "project_id", "milestone_id", "assigned_to", "priority", "status", "due_date", "pct_complete", "_delivery"],
        computed=[("_wbs", "ID", "المعرف"), ("_overdue_days", "Days Overdue", "أيام التأخير"), ("_delivery", "Delivery Status", "حالة التسليم"),
                  ("_remaining_hrs", "Remaining Effort (hrs)", "الجهد المتبقي")],
        filters=["project_id", "milestone_id", "assigned_to", "status", "priority", "category"],
    ),
    "adjustments": dict(
        table="adjustments", en="Score Adjustments", ar="تعديلات التقييم", module="performance", owner="username", key=None,
        date_field="adj_date", icon="plus-slash-minus",
        sections=[("Adjustment", "التعديل")],
        fields=[
            F("username", "Employee", "الموظف", "user", sec=0, req=True),
            F("adj_date", "Date", "التاريخ", "date", sec=0, req=True),
            F("kpi", "KPI", "المؤشر", "select:kpi_names", sec=0, req=True),
            F("adj_type", "Add / Deduct", "إضافة / خصم", "select:add_deduct", sec=0, req=True),
            F("points", "Points (% points)", "النقاط", "num", sec=0, req=True),
            F("reason", "Comment / Reason", "السبب", "textarea", sec=0),
            F("added_by", "Added By", "أضافها", sec=0),
        ],
        list_cols=["username", "adj_date", "kpi", "adj_type", "points", "reason", "added_by"], computed=[], filters=["username", "kpi"],
    ),
    "holidays": dict(
        table="holidays", en="Public Holidays", ar="الإجازات الرسمية", module="settings", owner=None, key="hdate", date_field="hdate", icon="sun",
        sections=[("Holiday", "الإجازة")],
        fields=[F("hdate", "Date", "التاريخ", "date", sec=0, req=True), F("name", "Holiday", "الإجازة", sec=0)],
        list_cols=["hdate", "name"], computed=[], filters=[],
    ),
}

# Drop-down lists (editable in Settings). key: (label_en, label_ar, default values)
LISTS = {
    "sr_class": ("SR Classification / Type of Complaint", "تصنيف الشكوى", ["General", "Financial", "Delivery", "Missing Information", "Assurance", "Sales", "Retention"]),
    "service_type": ("Service Type", "نوع الخدمة", ["GSM", "LL", "Data", "ICT"]),
    "segment": ("Customer Segment", "شريحة العميل", ["Consumer", "Business", "Enterprise", "Government", "VIP"]),
    "area": ("Area", "المنطقة", ["Central", "Western", "Eastern", "Southern", "Northern"]),
    "gen_status": ("General Complaint Status", "حالة الشكوى", ["Open", "In Progress", "Pending", "Resolved", "Closed", "Cancelled"]),
    "closed_status": ("Status values that mean resolved/closed", "قيم الحالة التي تعني الحل", ["Resolved", "Closed", "Completed", "Cancelled"]),
    "wrong_reason": ("Reason of Wrong", "سبب الخطأ", ["Wrong categorization", "Incomplete information", "Wrong resolution", "Closed without resolution",
                                                    "Customer not contacted", "Wrong customer / service details", "Process not followed", "Duplicate complaint", "Other"]),
    "quality": ("Quality Check", "فحص الجودة", ["Pass", "Fail", "Not Checked"]),
    "cst_status": ("CST Status", "حالة الهيئة", ["With CST", "Internal Resolution"]),
    "emp_status": ("Employee Status", "حالة الموظف", ["Active", "Inactive"]),
    "meeting_type": ("Meeting Type", "نوع الاجتماع", ["Team Meeting", "One-to-One", "CST Review", "Management Review", "Quality Calibration"]),
    "action_status": ("Action Status", "حالة الإجراء", ["Open", "In Progress", "Done"]),
    "task_status": ("Task Status", "حالة المهمة", ["Not Started", "In Progress", "On Hold", "Completed", "Cancelled"]),
    "task_category": ("Task Category", "تصنيف المهمة", ["Complaint Follow-up", "CST Escalation", "Process Improvement", "Reporting", "Training", "Quality Review", "Project", "Other"]),
    "priority": ("Priority", "الأولوية", ["Critical", "High", "Medium", "Low"]),
    "project_status": ("Project Status", "حالة المشروع", ["Planned", "Active", "On Hold", "Completed", "Cancelled"]),
    "milestone_status": ("Milestone Status", "حالة المرحلة", ["Not Started", "In Progress", "Completed", "At Risk", "Missed"]),
    "add_deduct": ("Add / Deduct", "إضافة / خصم", ["Add", "Deduct"]),
    "kpi_names": ("KPI names (for adjustments)", "أسماء المؤشرات", ["Employee SLA Compliance %", "Accuracy %", "CSAT Average", "Quality Check Pass %",
                                                                    "CST SLA Compliance %", "Task On-Time Completion %", "Overall"]),
}

# Calendar codes: code -> (en, ar, bg colour, text colour, counts as leave)
CAL_CODES = {
    "V": ("Vacation", "إجازة", "#FF375E", "#fff", True),
    "D": ("On Duty", "مناوب", "#4F008C", "#fff", False),
    "S": ("Sick Leave", "إجازة مرضية", "#F4B183", "#000", True),
    "T": ("Training", "تدريب", "#C9A7E4", "#000", True),
    "O": ("Other Leave / Off", "إجازة أخرى", "#A6A6A6", "#fff", True),
}

# KPIs: key, en, ar, default target, weight, format
KPIS = [
    ("emp_sla", "Employee SLA Compliance %", "نسبة الالتزام باتفاقية الموظف", 0.90, 0.25, "pct"),
    ("accuracy", "Accuracy %", "نسبة الدقة", 0.95, 0.20, "pct"),
    ("csat", "CSAT Average", "متوسط رضا العملاء", 4.2, 0.20, "num"),
    ("quality", "Quality Check Pass %", "نسبة اجتياز الجودة", 0.90, 0.15, "pct"),
    ("cst_sla", "CST SLA Compliance %", "التزام شكاوى الهيئة", 0.85, 0.10, "pct"),
    ("tasks", "Task On-Time Completion %", "إنجاز المهام في الوقت", 0.90, 0.10, "pct"),
]

DEFAULT_SETTINGS = {
    "app_name": "General Complaints Performance Dashboard",
    "gen_sla_overall": "5", "gen_sla_employee": "3", "cst_sla_default": "15",
    "weekend": "4,5",  # Python weekday numbers: Mon=0 ... Fri=4, Sat=5
    "csat_max": "5", "csat_satisfied": "4", "csat_dissatisfied": "2",
    "kpi_cap": "1.2", "rating_exceeds": "1.0", "rating_meets": "0.9", "rating_partial": "0.75",
    "vacation_default": "30",
    "esc_gen_l1_days": "3", "esc_gen_l2_days": "5", "esc_cst_level": "2", "esc_enabled": "1",
    "esc_l1_name": "Team Lead", "esc_l1_email": "", "esc_l2_name": "Manager", "esc_l2_email": "", "esc_cc_owner": "1",
    "email_subject_en": "[Escalation L{level}] {ref} - delayed {kind} complaint ({wd} working days)",
    "email_body_en": ("Dear {recipient_name},\n\nThe following {kind} complaint has exceeded its SLA and is escalated to Level {level}:\n\n"
                      "- Reference: {ref}\n- Owner: {owner_name} ({owner})\n- Opened / Created: {opened}\n- Working days elapsed: {wd}\n"
                      "- SLA target: {sla} working days\n- Classification: {classification}\n- Customer ID: {customer_id}\n- Status: {status}\n"
                      "- Description: {description}\n\nKindly support to resolve it as soon as possible.\n\nBest regards,\n{sender_name}"),
    "email_subject_ar": "[تصعيد مستوى {level}] {ref} - شكوى {kind} متأخرة ({wd} أيام عمل)",
    "email_body_ar": ("الأستاذ/ {recipient_name} المحترم،\n\nنفيدكم بأن الشكوى التالية تجاوزت مدة اتفاقية مستوى الخدمة وتم تصعيدها إلى المستوى {level}:\n\n"
                      "- المرجع: {ref}\n- المسؤول: {owner_name} ({owner})\n- تاريخ الفتح: {opened}\n- أيام العمل المنقضية: {wd}\n"
                      "- المستهدف: {sla} أيام عمل\n- التصنيف: {classification}\n- رقم العميل: {customer_id}\n- الحالة: {status}\n"
                      "- الوصف: {description}\n\nنأمل دعمكم لحلها في أسرع وقت.\n\nمع خالص التحية،\n{sender_name}"),
    "port": "8765",
}

TEAM_SEED = [("aasnd", "Abdullah A. Alsanad", "aasnd@stc.com.sa"), ("amukhayta", "Abdullatef I. Al Makhaitah", "amukhayta@stc.com.sa"),
             ("aaqader", "Ahmad H. Al Abdalqader", "aaqader@stc.com.sa"), ("fmaddosari", "Faisal M. Aldossari", "fmaddosari@stc.com.sa"),
             ("falsabaan.c", "Faisal S. Alsabaan", "falsabaan.c@stc.com.sa"), ("isdhebaiey", "Ibrahim S. Aldobaie", "isdhebaiey@stc.com.sa"),
             ("mmmotrairi", "Mutlaq M. Al Mutairi", "mmmotrairi@stc.com.sa")]

# Modules and actions for the privilege matrix
MODULES = [("dashboard", "Dashboard", "لوحة المؤشرات"), ("general", "General Complaints", "الشكاوى العامة"), ("cst", "CST Complaints", "شكاوى الهيئة"),
           ("escalations", "Escalations", "التصعيدات"), ("performance", "Employee Performance", "أداء الموظفين"), ("tasks", "Tasks & Milestones", "المهام والمراحل"),
           ("meetings", "Meetings", "الاجتماعات"), ("calendar", "Team Calendar", "تقويم الفريق"), ("team", "Team", "الفريق"),
           ("monthly", "Monthly Totals", "الإجماليات الشهرية"), ("reports", "Reports", "التقارير"), ("settings", "Settings", "الإعدادات"),
           ("admin", "Control Panel (users, roles, backup)", "لوحة التحكم")]
ACTIONS = [("view", "View", "عرض"), ("add", "Add", "إضافة"), ("edit", "Edit", "تعديل"), ("delete", "Delete", "حذف"),
           ("export", "Export", "تصدير"), ("import", "Import", "استيراد")]


def _all(*acts):
    return {m: list(acts) for m, *_ in MODULES}


ALL_ACTS = [a for a, *_ in ACTIONS]
ROLE_SEED = {
    "Administrator": dict(scope="all", perms=_all(*ALL_ACTS), desc="Full access including control panel"),
    "Manager": dict(scope="all", perms={**_all(*ALL_ACTS), "admin": []}, desc="Everything except users/roles/backup"),
    "Team Lead": dict(scope="all", perms={**{m: ["view", "add", "edit", "export", "import"] for m, *_ in MODULES}, "admin": [], "settings": ["view"]},
                      desc="Manage complaints, tasks and the team; no deletions"),
    "Agent": dict(scope="own", perms={"dashboard": ["view"], "general": ["view", "edit", "export"], "cst": ["view", "edit", "export"],
                                      "escalations": ["view"], "performance": ["view"], "tasks": ["view", "edit"], "meetings": ["view"],
                                      "calendar": ["view"], "reports": ["view", "export"]},
                  desc="Sees and updates only own records"),
    "Viewer": dict(scope="all", perms={m: ["view", "export"] for m, *_ in MODULES if m not in ("admin", "settings")}, desc="Read-only"),
}
