"""English text is the key; Arabic translation is the value."""
AR = {
    # navigation & common
    "Dashboard": "لوحة المؤشرات", "General Complaints": "الشكاوى العامة", "CST Complaints": "شكاوى الهيئة", "Escalations": "التصعيدات",
    "Employee Performance": "أداء الموظفين", "Tasks & Milestones": "المهام والمراحل", "Meetings": "الاجتماعات", "Team Calendar": "تقويم الفريق",
    "Team": "الفريق", "Monthly Totals": "الإجماليات الشهرية", "Reports": "التقارير", "Settings": "الإعدادات", "Control Panel": "لوحة التحكم",
    "Logout": "تسجيل الخروج", "Login": "تسجيل الدخول", "Username": "اسم المستخدم", "Password": "كلمة المرور", "Sign in": "دخول",
    "Change password": "تغيير كلمة المرور", "New password": "كلمة المرور الجديدة", "Confirm password": "تأكيد كلمة المرور",
    "Current password": "كلمة المرور الحالية", "Save": "حفظ", "Cancel": "إلغاء", "Delete": "حذف", "Edit": "تعديل", "Add": "إضافة", "New": "جديد",
    "Search": "بحث", "Filter": "تصفية", "Clear": "مسح", "Export to Excel": "تصدير إلى Excel", "Import": "استيراد", "Export": "تصدير", "Back": "رجوع",
    "Actions": "إجراءات", "All": "الكل", "Yes": "نعم", "No": "لا", "From": "من", "To": "إلى", "Year": "السنة", "Period": "الفترة", "Month": "الشهر",
    "Employee": "الموظف", "Apply": "تطبيق", "Total": "الإجمالي", "records": "سجل", "No records found.": "لا توجد سجلات.", "Saved.": "تم الحفظ.",
    "Deleted.": "تم الحذف.", "Are you sure you want to delete this record?": "هل أنت متأكد من حذف هذا السجل؟", "Details": "التفاصيل",
    "Language": "اللغة", "Exit application": "إغلاق التطبيق", "Notifications": "التنبيهات", "View all": "عرض الكل", "Open": "مفتوح",
    "Status": "الحالة", "Owner": "المالك", "Name": "الاسم", "Date": "التاريخ", "Notes": "ملاحظات", "Description": "الوصف", "Previous": "السابق",
    "Next": "التالي", "Page": "صفحة", "of": "من", "Close": "إغلاق", "Help": "مساعدة", "Profile": "الملف الشخصي",
    "You do not have permission for this action.": "ليس لديك صلاحية لهذا الإجراء.", "Invalid username or password.": "اسم المستخدم أو كلمة المرور غير صحيحة.",
    "Please change the default password.": "يرجى تغيير كلمة المرور الافتراضية.", "Passwords do not match.": "كلمتا المرور غير متطابقتين.",
    "Password must be at least 6 characters.": "يجب ألا تقل كلمة المرور عن 6 أحرف.", "Password changed.": "تم تغيير كلمة المرور.",
    # dashboard
    "General Complaints Performance": "أداء الشكاوى العامة", "Total Complaints": "إجمالي الشكاوى", "Open Backlog": "المتراكم المفتوح",
    "Resolved": "المحلولة", "Overall SLA (5 WD)": "اتفاقية الخدمة العامة (5 أيام)", "Avg Resolution (WD)": "متوسط مدة الحل (أيام عمل)",
    "Wrong %": "نسبة الأخطاء", "Open Past SLA": "مفتوحة متجاوزة", "Quality Pass %": "نسبة اجتياز الجودة", "Escalated to CST %": "نسبة التصعيد للهيئة",
    "CST Open": "مفتوحة لدى الهيئة", "CST SLA Compliance": "التزام اتفاقية الهيئة", "CST Avg E2E (WD)": "متوسط المدة الكاملة",
    "Pre-decision": "القرار المبدئي", "Decision": "القرار", "CST At Risk / Overdue": "معرضة للتأخير / متأخرة",
    "Customer Experience (CSAT)": "تجربة العميل (رضا العملاء)", "CSAT Responses": "ردود التقييم", "Response Rate": "نسبة الاستجابة",
    "CSAT Average": "متوسط الرضا", "Satisfied %": "نسبة الراضين", "Dissatisfied % of Complaints": "نسبة غير الراضين من الشكاوى",
    "Dissatisfied Customers": "العملاء غير الراضين", "Dissatisfied % of Responses": "نسبة غير الراضين من الردود", "Net CSAT": "صافي الرضا",
    "Team Performance": "أداء الفريق", "Monthly Trend": "الاتجاه الشهري", "Breakdowns": "التفصيلات", "KPI Score": "درجة الأداء", "Rank": "الترتيب",
    "Employee SLA (3 WD)": "اتفاقية الموظف (3 أيام)", "Accuracy %": "نسبة الدقة", "CST Owned": "شكاوى الهيئة", "Open Tasks": "مهام مفتوحة",
    "Overdue Tasks": "مهام متأخرة", "Task On-Time %": "إنجاز المهام في الوقت", "Complaints": "الشكاوى", "Open": "مفتوحة", "Rating": "التقييم",
    "Reasons of Wrong": "أسباب الأخطاء", "By SR Classification": "حسب التصنيف", "By Customer Segment": "حسب الشريحة", "By Service Type": "حسب نوع الخدمة",
    "CST by Type": "الهيئة حسب النوع", "CST Stage": "مرحلة الهيئة", "Open Backlog Aging (working days)": "أعمار المتراكم (أيام عمل)",
    "CSAT Distribution": "توزيع التقييم", "Signals": "مؤشرات تنبيه", "Tasks by Status": "المهام حسب الحالة", "Meetings & Actions": "الاجتماعات والإجراءات",
    "Quality Check": "فحص الجودة", "Custom": "مخصص", "Monthly Volume: General vs CST": "الحجم الشهري: عامة مقابل الهيئة",
    "SLA Compliance Trend": "اتجاه الالتزام", "CSAT Trend": "اتجاه الرضا", "Wrong % vs Quality %": "الأخطاء مقابل الجودة",
    "Team KPI Score": "درجات أداء الفريق", "Team Workload": "عبء العمل", "Complaints by Area": "الشكاوى حسب المنطقة",
    # escalations
    "Delayed complaint escalations": "تصعيدات الشكاوى المتأخرة", "Level": "المستوى", "Reference": "المرجع", "Working days": "أيام العمل",
    "SLA": "الاتفاقية", "Raised": "تاريخ التصعيد", "Email template": "قالب البريد", "Copy subject": "نسخ العنوان", "Copy body": "نسخ النص",
    "Copy all": "نسخ الكل", "Open in email app": "فتح في برنامج البريد", "Mark email sent": "تم إرسال البريد", "Acknowledge": "استلام",
    "Close escalation": "إغلاق التصعيد", "Copied!": "تم النسخ!", "Subject": "العنوان", "Body": "النص", "Template language": "لغة القالب",
    "Run check now": "فحص الآن", "new escalation(s)": "تصعيد جديد", "Open escalations": "التصعيدات المفتوحة",
    # tasks
    "Milestone Tracker": "متابعة المراحل", "Timeline": "الجدول الزمني", "Board": "اللوحة", "Projects": "المشاريع", "Milestones": "المراحل",
    "Tasks": "المهام", "Task updates": "تحديثات المهمة", "Add update": "إضافة تحديث", "Progress": "التقدم", "Health": "الحالة العامة",
    "Planned": "المخطط", "Forecast": "المتوقع", "Actual": "الفعلي", "Variance": "الانحراف", "days": "أيام",
    # reports
    "Generate report": "إنشاء التقرير", "Report type": "نوع التقرير", "Format": "الصيغة",
    # misc
    "Backup & Restore": "النسخ الاحتياطي والاستعادة", "Users": "المستخدمون", "Roles & Privileges": "الأدوار والصلاحيات", "Audit Log": "سجل التدقيق",
    "Database": "قاعدة البيانات", "Download backup": "تنزيل نسخة احتياطية", "Restore from backup": "استعادة من نسخة", "Lists": "القوائم",
    "KPI Targets": "مستهدفات المؤشرات", "Email Templates": "قوالب البريد", "Holidays": "الإجازات", "General": "عام", "Scope": "النطاق",
    "Own records only": "سجلاته فقط", "All records": "كل السجلات", "Role": "الدور", "Active": "نشط", "Linked employee": "الموظف المرتبط",
    "Reset password": "إعادة تعيين كلمة المرور", "Last login": "آخر دخول", "Mark days": "تحديد الأيام", "Annual summary": "الملخص السنوي",
    "Working days available": "أيام العمل المتاحة", "Vacation balance": "رصيد الإجازة", "Entitlement": "الاستحقاق",
    "Score adjustments": "تعديلات التقييم", "Period performance": "الأداء حسب الفترة", "KPI": "المؤشر", "Target": "المستهدف", "Weight": "الوزن",
    "Achievement": "نسبة التحقيق", "Weighted": "الموزون", "Adjustment": "التعديل", "Final score": "الدرجة النهائية", "Overall score": "الدرجة الإجمالية",
    "Import from Excel": "استيراد من Excel", "Upload": "رفع", "Welcome": "مرحباً",
}


def translate(text, lang):
    if lang == "ar":
        return AR.get(text, text)
    return text
