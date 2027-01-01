"""Builds locale/ar/LC_MESSAGES/django.po + .mo (no GNU gettext needed).
Add new strings to AR below, run:  python scripts/build_locale.py
It also reports strings used in code/templates that have no Arabic translation yet."""
import re, sys
from pathlib import Path
import polib

ROOT = Path(__file__).resolve().parent.parent
AR = {
 "Dashboard":"لوحة التحكم","Operations":"العمليات","Students":"الطلاب","Receipt books":"دفاتر الإيصالات","Receivables":"المدفوعات",
 "Reports":"التقارير","Financial reports":"التقارير المالية","Arrears":"المتأخرات","Administration":"الإدارة","Settings":"الإعدادات",
 "Roles & permissions":"الأدوار والصلاحيات","Backup & restore":"النسخ الاحتياطي والاستعادة","Academic year":"العام الدراسي",
 "Sign out":"تسجيل الخروج","School accounting system":"نظام محاسبة المدرسة","Invalid username or password.":"اسم المستخدم أو كلمة المرور غير صحيحة.",
 "Username":"اسم المستخدم","Password":"كلمة المرور","Sign in":"تسجيل الدخول",
 "Executive dashboard":"لوحة المؤشرات التنفيذية","Total students":"إجمالي الطلاب","use the bus":"يستخدمون الأتوبيس",
 "Total expected fees":"إجمالي الرسوم المتوقعة","Total collected":"إجمالي المحصّل","collection rate":"نسبة التحصيل",
 "Total remaining balances":"إجمالي الأرصدة المتبقية","students with balances":"طالب عليهم أرصدة","Total discounts applied":"إجمالي الخصومات",
 "Collection progress":"تقدّم التحصيل","Top debtors":"أعلى المدينين","Student":"الطالب","Grade level":"المرحلة / الصف","Expected":"المتوقع","Paid":"المدفوع",
 "Remaining":"المتبقي","No outstanding balances.":"لا توجد أرصدة مستحقة.",
 "System settings":"إعدادات النظام","General":"عام","Academic years":"الأعوام الدراسية","Grade levels":"المراحل الدراسية","Payment methods":"طرق الدفع",
 "Fee & expense categories":"فئات الرسوم والمصروفات","Users":"المستخدمون","Edit":"تعديل","School information":"بيانات المدرسة","Add new":"إضافة جديد",
 "Save":"حفظ","Cancel":"إلغاء","Administrator":"مدير النظام","Current":"الحالي","Expense":"مصروف","Inactive":"غير نشط","Delete this item?":"حذف هذا العنصر؟",
 "Nothing here yet.":"لا يوجد شيء بعد.","Saved.":"تم الحفظ.","Deleted.":"تم الحذف.","You cannot delete your own account.":"لا يمكنك حذف حسابك الخاص.",
 "This item is in use and cannot be deleted. Deactivate it instead.":"هذا العنصر مستخدم ولا يمكن حذفه. قم بتعطيله بدلاً من ذلك.",
 "Create a role, tick what it may do, then assign the role to users in Settings → Users.":"أنشئ دوراً وحدد صلاحياته ثم عيّنه للمستخدمين من الإعدادات ← المستخدمون.",
 "Role name":"اسم الدور","Type an existing role name to overwrite its permissions.":"اكتب اسم دور موجود لاستبدال صلاحياته.","Save role":"حفظ الدور","Existing roles":"الأدوار الحالية",
 "This installation uses a server database. Use pg_dump / mysqldump for backups.":"هذا النظام يستخدم قاعدة بيانات خادم. استخدم pg_dump / mysqldump للنسخ الاحتياطي.",
 "Use pg_dump / mysqldump for this database engine.":"استخدم pg_dump / mysqldump لهذا النوع من قواعد البيانات.",
 "Download full backup":"تنزيل نسخة احتياطية كاملة","Creates a consistent copy of the entire database in one file. Keep copies on a USB drive or cloud storage.":"ينشئ نسخة متسقة من كامل قاعدة البيانات في ملف واحد. احتفظ بنسخ على فلاش أو تخزين سحابي.",
 "Download backup":"تنزيل النسخة","Restore from backup":"الاستعادة من نسخة احتياطية","Warning: this replaces ALL current data. A safety copy of the current database is saved first.":"تحذير: سيتم استبدال جميع البيانات الحالية. يتم حفظ نسخة أمان من القاعدة الحالية أولاً.",
 "Replace all current data with this backup?":"استبدال كل البيانات الحالية بهذه النسخة؟","Restore":"استعادة","Database restored successfully. Please sign in again.":"تمت استعادة قاعدة البيانات بنجاح. يرجى تسجيل الدخول مجدداً.",
 "New student":"طالب جديد","Edit student":"تعديل بيانات طالب","Search by name or ID":"بحث بالاسم أو الرقم","All grade levels":"كل المراحل","Filter":"تصفية","Student ID":"رقم الطالب",
 "Full name":"الاسم الكامل","Net tuition":"صافي المصروفات","Bus fee":"رسوم الأتوبيس","No students found.":"لا يوجد طلاب.","Student & guardian":"الطالب وولي الأمر","Financial setup":"الإعداد المالي","Net tuition fee":"صافي المصروفات الدراسية",
 # model labels
 "School name":"اسم المدرسة","School name (English)":"اسم المدرسة (بالإنجليزية)","Address":"العنوان","Phone":"الهاتف","Currency code":"رمز العملة","Currency symbol":"رمز العملة المختصر","Receipt footer":"تذييل الإيصال",
 "School settings":"إعدادات المدرسة","Name":"الاسم","Start date":"تاريخ البداية","End date":"تاريخ النهاية","Name (Arabic)":"الاسم (بالعربية)","Name (English)":"الاسم (بالإنجليزية)","Order":"الترتيب",
 "Default tuition":"المصروفات الافتراضية","Active":"نشط","Fee":"رسوم","Type":"النوع","Default amount":"المبلغ الافتراضي","Tuition (system)":"مصروفات دراسية (نظام)","Bus (system)":"أتوبيس (نظام)",
 "Withdrawn":"منسحب","Graduated":"متخرج","Gender":"النوع","Male":"ذكر","Female":"أنثى","Birth date":"تاريخ الميلاد","Academic year ":"العام الدراسي","Enrollment start date":"تاريخ بدء الالتحاق","Status":"الحالة",
 "Guardian name":"اسم ولي الأمر","Relation":"صلة القرابة","Guardian phone":"هاتف ولي الأمر","Alternative phone":"هاتف بديل","Email":"البريد الإلكتروني","Notes":"ملاحظات",
 "Base tuition fee":"المصروفات الأساسية","Discount amount":"مبلغ الخصم","Bus subscription":"اشتراك الأتوبيس","Discount cannot exceed the base tuition.":"لا يمكن أن يتجاوز الخصم المصروفات الأساسية.",
 "Roles":"الأدوار","Leave blank to keep the current password.":"اتركه فارغاً للإبقاء على كلمة المرور الحالية.",
 "Book number":"رقم الدفتر","Starting receipt no.":"رقم الإيصال الأول","Ending receipt no.":"رقم الإيصال الأخير","Assigned collector":"المحصّل المسؤول","Date":"التاريخ","Receipt no.":"رقم الإيصال",
 "Reference (bank/card)":"المرجع (بنك/بطاقة)","Ending number must be ≥ starting number.":"رقم النهاية يجب أن يكون أكبر من أو يساوي البداية.","This receipt range overlaps another receipt book.":"هذا النطاق يتداخل مع دفتر إيصالات آخر.",
 "This range overlaps another receipt book.":"هذا النطاق يتداخل مع دفتر إيصالات آخر.","Receipt number is outside this book's range.":"رقم الإيصال خارج نطاق هذا الدفتر.",
 "Academic year":"العام الدراسي","Current":"الحالي",
}

AR.update({
 "Balance details":"تفاصيل الأرصدة","Account":"الحساب","Type":"النوع","Reference":"المرجع","Description":"الوصف","Incoming":"وارد","Outgoing":"صادر","Balance":"الرصيد",
 "Fee collection":"سداد رسوم","Expense":"مصروف","Transfer received":"تحويل مستلم","Transfer sent":"تحويل مرسل","Advance issued":"سلفة مصروفة","Advance received":"سلفة مستلمة","Advance returned":"سلفة مردودة",
 "No transactions in this period.":"لا توجد حركات في هذه الفترة.","No account found. Add cashiers or bank/wallet methods in Settings.":"لا يوجد حساب. أضف كاشير أو وسيلة دفع بنكية/محفظة من الإعدادات.",
 "Collections vs expenses (last 6 months)":"التحصيل مقابل المصروفات (آخر 6 شهور)","Collections":"التحصيلات",
 "Search students…":"بحث عن طالب…",
 "Add":"إضافة","Add an extra charge (uniform, books, registration form…)":"إضافة رسوم إضافية (زي مدرسي، كتب، استمارة تسجيل…)","Allocate the amount":"توزيع المبلغ",
 "Amount":"المبلغ","Amounts cannot be negative.":"لا يمكن أن تكون المبالغ سالبة.","Annual summary":"الملخص السنوي","Annual summary report":"تقرير الملخص السنوي",
 "Apply":"تطبيق","Arrears report":"تقرير المتأخرات","Back":"رجوع","Balance":"الرصيد","Book is full":"الدفتر مكتمل","Breakdown":"التفصيل",
 "By category":"حسب الفئة","By payment method":"حسب طريقة الدفع","Category":"الفئة","Charge added.":"تمت إضافة الرسوم.","Charges":"الرسوم",
 "Choose an Excel file first.":"اختر ملف إكسل أولاً.","Click a remaining balance to fill that category.":"اضغط على الرصيد المتبقي لتعبئة الفئة.",
 "Collector":"المحصّل","Daily summary":"الملخص اليومي","Daily summary report":"تقرير الملخص اليومي","Days":"الأيام","Delete this receivable?":"حذف هذه الدفعة؟",
 "Description":"البيان","Discount":"خصم","Discounts":"الخصومات",
 "Download the template, fill it offline, then upload it. Existing students (same ID) are updated.":"نزّل النموذج واملأه ثم ارفعه. الطلاب الموجودون (نفس الرقم) يتم تحديثهم.",
 "Edit receipt book":"تعديل دفتر إيصالات","Enter an amount for at least one category.":"أدخل مبلغاً لفئة واحدة على الأقل.",
 "Excel import & export":"استيراد وتصدير إكسل","Existing receivables use receipt numbers outside this range.":"توجد مدفوعات بأرقام إيصالات خارج هذا النطاق.",
 "Export all data":"تصدير كل البيانات",
 "Export everything (settings, students, receipt books, charges, payments) into one Excel file. Importing such a file adds missing records and updates existing ones; it never deletes. For an exact copy of the whole system use Backup & restore.":"صدّر كل شيء (الإعدادات، الطلاب، دفاتر الإيصالات، الرسوم، المدفوعات) في ملف إكسل واحد. الاستيراد يضيف السجلات الناقصة ويحدّث الموجودة ولا يحذف شيئاً. للحصول على نسخة طبق الأصل استخدم النسخ الاحتياطي والاستعادة.",
 "Extra charges":"الرسوم الإضافية","Fill remaining":"تعبئة المتبقي","From":"من","Full data export / import":"تصدير / استيراد كامل البيانات","Import":"استيراد",
 "Import cancelled: nothing was saved. Fix the rows below and upload again.":"تم إلغاء الاستيراد ولم يُحفظ شيء. صحّح الصفوف أدناه وأعد الرفع.",
 "Import finished: %(c)s added, %(u)s updated, %(s)s skipped.":"اكتمل الاستيراد: %(c)s مضاف، %(u)s محدّث، %(s)s متخطى.",
 "Import full file":"استيراد الملف الكامل","Import this file into the system?":"استيراد هذا الملف إلى النظام؟","Invalid amount.":"مبلغ غير صالح.","Invalid charge.":"رسوم غير صالحة.",
 "Last receivable":"آخر دفعة","Monthly summary":"الملخص الشهري","Monthly summary report":"تقرير الملخص الشهري","New receivable":"دفعة جديدة","Next free":"التالي المتاح","Next free no.":"أول رقم متاح",
 "No receivables found.":"لا توجد مدفوعات.","No receivables in this period.":"لا توجد مدفوعات في هذه الفترة.","No receipt books registered yet.":"لم يتم تسجيل دفاتر إيصالات بعد.","No transactions.":"لا توجد حركات.",
 "One row per category. Rows with the same book and receipt number form one payment. Receipts already in the system are skipped.":"صف لكل فئة. الصفوف التي لها نفس الدفتر ورقم الإيصال تُعتبر دفعة واحدة. الإيصالات الموجودة مسبقاً يتم تخطيها.",
 "Payment":"دفعة","Receivable deleted. The receipt number is free again.":"تم حذف الدفعة. رقم الإيصال أصبح متاحاً مجدداً.","Receivable details":"بيانات الدفعة","Payment method":"طريقة الدفع",
 "Payment receipt":"إيصال دفع","Receivable saved.":"تم حفظ الدفعة.","Receivables template":"نموذج المدفوعات","Period":"الفترة","Print":"طباعة","Problem":"المشكلة","Problems found":"تم العثور على مشاكل",
 "Range":"النطاق","Receipt":"الإيصال","Receipt book":"دفتر الإيصالات","Receipts":"الإيصالات","Reference":"المرجع","Register an active receipt book first.":"سجّل دفتر إيصالات نشطاً أولاً.",
 "Register book":"تسجيل دفتر","Register receipt book":"تسجيل دفتر إيصالات","Row":"الصف","Save receivable":"حفظ الدفعة","Sheet":"الورقة","Statement":"كشف الحساب","Student account statement":"كشف حساب الطالب",
 "Student name, ID or receipt no.":"اسم الطالب أو رقمه أو رقم الإيصال","Student not found. Pick one from the list.":"الطالب غير موجود. اختره من القائمة.","Students template":"نموذج الطلاب","Summary":"الملخص",
 "System categories cannot be deleted.":"لا يمكن حذف الفئات الأساسية للنظام.","This book has receivables and cannot be deleted. Deactivate it instead.":"هذا الدفتر عليه مدفوعات ولا يمكن حذفه. قم بتعطيله بدلاً من ذلك.",
 "This receipt number is already used.":"رقم الإيصال مستخدم مسبقاً.","To":"إلى","Total":"الإجمالي","Total receipts":"عدد الإيصالات","Total receipts count is calculated automatically from the start and end numbers.":"عدد الإيصالات يُحسب تلقائياً من رقم البداية والنهاية.",
 "Total received":"إجمالي المستلم","Used":"المستخدم","—":"—",
})

AR.update({"Grade summary":"ملخص المراحل الدراسية","Import from Excel":"استيراد من إكسل","Bus":"الأتوبيس","Collected":"المحصّل","Collection rate":"نسبة التحصيل","Collection rate %":"نسبة التحصيل %"})

AR.update({
 "Expenses":"المصروفات","Expense items":"بنود المصروفات","Cashiers":"أمناء الصندوق","Cashier":"أمين الصندوق","Cashier name":"اسم أمين الصندوق","Linked system user":"مستخدم النظام المرتبط",
 "No linked user":"غير مرتبط بمستخدم","Opening balance":"الرصيد الافتتاحي","Cash":"نقدي","Cash (requires a cashier)":"نقدي (يتطلب أمين صندوق)","Expense category":"فئة المصروف","Expense item":"بند المصروف",
 "Create at least one category of type Expense first (Fee & expense categories tab).":"أنشئ فئة واحدة على الأقل من نوع مصروف أولاً (تبويب فئات الرسوم والمصروفات).",
 "Record an expense":"تسجيل مصروف","Select the cashier who paid in cash.":"اختر أمين الصندوق الذي دفع نقداً.","This item does not belong to the selected category.":"هذا البند لا يتبع الفئة المختارة.",
 "Transfer between cashiers":"تحويل بين أمناء الصندوق","From cashier":"من أمين الصندوق","To cashier":"إلى أمين الصندوق","Transfer":"تحويل","Choose two different cashiers.":"اختر أمينَي صندوق مختلفين.",
 "Amount must be greater than zero.":"يجب أن يكون المبلغ أكبر من صفر.","Expense saved.":"تم حفظ المصروف.","Transfer saved.":"تم حفظ التحويل.","Spent":"المصروف","No expenses recorded.":"لا توجد مصروفات مسجلة.",
 "Recent cashier transfers":"آخر التحويلات بين الصناديق","No cashiers defined yet. Add them in Settings → Cashiers.":"لم يتم تعريف أمناء صندوق بعد. أضفهم من الإعدادات ← أمناء الصندوق.",
 "Opening + collected + transfers in − transfers out − expenses":"الافتتاحي + المحصّل + التحويلات الواردة − التحويلات الصادرة − المصروفات",
 "Change password":"تغيير كلمة المرور","Change a user's password":"تغيير كلمة مرور مستخدم","Choose a user":"اختر مستخدماً","Choose a user.":"اختر مستخدماً.","My profile":"ملفي الشخصي","Account":"الحساب",
 "Password changed for %(u)s.":"تم تغيير كلمة مرور %(u)s.","Your password was changed.":"تم تغيير كلمة مرورك.","Only an administrator can change an administrator's password.":"فقط مدير النظام يمكنه تغيير كلمة مرور مدير.",
})

AR.update({"Income & expenses (monthly)":"الإيرادات والمصروفات (شهري)","Income & expenses (annual)":"الإيرادات والمصروفات (سنوي)","Income & expenses — monthly":"الإيرادات والمصروفات — شهري",
 "Income & expenses — annual":"الإيرادات والمصروفات — سنوي","Total expenses":"إجمالي المصروفات","Net result":"صافي النتيجة","Best day":"أفضل يوم","Best month":"أفضل شهر",
 "Income by category":"الإيرادات حسب الفئة","Expenses by category":"المصروفات حسب الفئة","Daily results":"النتائج اليومية","Monthly results":"النتائج الشهرية","Day":"اليوم","Month":"الشهر"})

AR.update({"Bus start date":"تاريخ بدء الأتوبيس","Bus start date cannot be before the enrollment date.":"تاريخ بدء الأتوبيس لا يمكن أن يسبق تاريخ الالتحاق."})

AR.update({"Latest receivables":"آخر المدفوعات","Latest expenses":"آخر المصروفات","View all":"عرض الكل"})

AR.update({
 "(administrators can do everything)":"(مدير النظام يملك كل الصلاحيات)","A fully settled advance is closed.":"العهدة التي تمت تصفيتها بالكامل تُغلق.",
 "A role bundles permissions (for example Accountant). Assign roles to users in Settings → Users. Use the shield icon there for extra per-user permissions.":"الدور يجمع صلاحيات (مثل: محاسب). عيّن الأدوار للمستخدمين من الإعدادات ← المستخدمون، واستخدم أيقونة الدرع هناك لصلاحيات إضافية لمستخدم محدد.",
 "A role with this name already exists.":"يوجد دور بهذا الاسم مسبقاً.","Add line":"إضافة سطر","Advance saved.":"تم حفظ العهدة.","Advance settlements":"تصفية العهد","Advances":"العُهد",
 "Advances (issue)":"العُهد (صرف)","Advances (petty cash)":"العُهد (صرف عهدة)","Advances held":"العُهد القائمة","Advances held by users":"العُهد لدى المستخدمين","Advances issued":"العُهد المصروفة",
 "Advances returned":"العُهد المرتجعة","All":"الكل","Available to settle":"المتاح للتصفية","Balances":"الأرصدة","Balances screen":"شاشة الأرصدة","Bank & wallets":"البنوك والمحافظ",
 "Bank transfer & mobile wallets":"التحويل البنكي والمحافظ الإلكترونية","Bus subscribers":"مشتركو الأتوبيس","Bus subscribers card":"بطاقة مشتركي الأتوبيس","By fee category":"حسب فئة الرسوم",
 "Cash received":"النقدية المستلمة","Cash returned to cashier":"النقدية المرتدة للصندوق","Cashier transfers":"التحويلات بين الصناديق","Cashiers (cash)":"أمناء الصندوق (نقدي)",
 "Choose a valid date.":"اختر تاريخاً صحيحاً.","Closing balance":"رصيد آخر المدة","Custodian (user)":"صاحب العهدة (مستخدم)","Delete":"حذف","Delete its settlements first.":"احذف تصفياتها أولاً.",
 "Delete student":"حذف الطالب","Delete this student permanently?":"حذف هذا الطالب نهائياً؟","Each line needs a category, an item of that category and an amount above zero.":"كل سطر يحتاج فئة وبنداً تابعاً لها ومبلغاً أكبر من صفر.",
 "Edit advance":"تعديل عهدة","Edit cashier transfer":"تعديل تحويل","Edit expense":"تعديل مصروف","Edit receivable":"تعديل دفعة","Edit role":"تعديل دور","Enter the spent expenses and/or the returned cash.":"أدخل المصروفات و/أو النقدية المرتدة.",
 "Expenses paid from the advance":"المصروفات المدفوعة من العهدة","Fee item":"بند الرسوم","Financial summary cards":"بطاقات الملخص المالي","Full Excel export / import":"تصدير / استيراد إكسل كامل","General settings":"الإعدادات العامة",
 "Granted by a role":"ممنوحة من دور","Income & expenses":"الإيرادات والمصروفات","Incoming":"الوارد","Incoming transfers":"التحويلات الواردة","Insufficient balance. Available: %(a)s":"الرصيد غير كافٍ. المتاح: %(a)s",
 "Invalid returned amount.":"مبلغ مرتد غير صالح.","Issue an advance":"صرف عهدة","Issued":"المصروف","Issued from cashier":"مصروفة من الصندوق","Left unsettled":"المتبقي دون تصفية","New role":"دور جديد",
 "No advances issued yet.":"لم تُصرف عُهد بعد.","No dashboard sections are enabled for your account. Ask an administrator.":"لا توجد أقسام مفعّلة في لوحة التحكم لحسابك. اطلب من مدير النظام.","No other fees assigned.":"لا توجد رسوم أخرى.",
 "Note: the balance of cashier %(c)s is now negative.":"تنبيه: رصيد أمين الصندوق %(c)s أصبح بالسالب.","Notes / description":"البيان","Open":"مفتوحة","Open advances":"العُهد المفتوحة",
 "Opening balance (bank / wallet)":"الرصيد الافتتاحي (بنك / محفظة)","Other fees":"رسوم أخرى","Outgoing":"الصادر","Outgoing transfers / expenses":"التحويلات الصادرة / المصروفات","Outstanding":"المتبقي",
 "Outstanding with custodians":"المتبقي لدى أصحاب العهد","Permissions":"الصلاحيات","Purpose":"الغرض","Recipient":"المستلم","Record new receivable":"تسجيل دفعة جديدة","Remaining balance":"الرصيد المتبقي","Reset":"إعادة ضبط",
 "Returned":"المرتد","Role name is required.":"اسم الدور مطلوب.","Save settlement":"حفظ التصفية","Save the student first, then you can assign other fees (uniform, books…).":"احفظ الطالب أولاً ثم أضف الرسوم الأخرى (الزي، الكتب…).",
 "Screen / document":"الشاشة / المستند","Set each account's starting balance in Settings → Payment methods.":"حدد الرصيد الافتتاحي لكل حساب من الإعدادات ← طرق الدفع.","Settle":"تصفية","Settle advance":"تصفية العهدة",
 "Settled":"تمت التصفية","Settlement":"تصفية","Settlement saved.":"تم حفظ التصفية.","Spent + returned (%(t)s) is more than the outstanding advance (%(a)s).":"المصروف + المرتد (%(t)s) أكبر من المتبقي من العهدة (%(a)s).",
 "Spent on expenses":"المنصرف على المصروفات","Statement of account":"كشف حساب","Student other fees":"رسوم الطالب الأخرى","Student saved. You can now add other fees below.":"تم حفظ الطالب. يمكنك الآن إضافة رسوم أخرى بالأسفل.",
 "Suspended":"موقوف","The amount leaves the cashier's balance now. The custodian settles it later by recording expenses and returning any unused cash.":"يُخصم المبلغ من رصيد الصندوق الآن. يقوم صاحب العهدة بالتصفية لاحقاً بتسجيل المصروفات وإرجاع المتبقي نقداً.",
 "These are extra permissions for this user only, on top of the user's role. Ticks greyed out come from a role.":"هذه صلاحيات إضافية لهذا المستخدم فقط فوق صلاحيات دوره. العلامات الرمادية قادمة من الدور.",
 "This advance already has settlements and cannot be edited.":"هذه العهدة لها تصفيات ولا يمكن تعديلها.","This expense belongs to an advance settlement. Delete the settlement instead.":"هذا المصروف تابع لتصفية عهدة. احذف التصفية بدلاً من ذلك.",
 "This expense belongs to an advance settlement. Edit the settlement instead.":"هذا المصروف تابع لتصفية عهدة. عدّل التصفية بدلاً من ذلك.","This student has receivables and cannot be deleted. Set the status to Withdrawn instead.":"هذا الطالب لديه مدفوعات ولا يمكن حذفه. غيّر حالته إلى منسحب.",
 "Toggle row":"تحديد الصف","Top students with the highest balances":"أعلى الطلاب من حيث الأرصدة المتبقية","Total due":"إجمالي المستحق","Total expenses this month":"إجمالي مصروفات هذا الشهر","Total students card":"بطاقة إجمالي الطلاب",
 "Transfers in":"التحويلات الواردة","Transfers sent":"التحويلات المرسلة لصناديق أخرى","User":"المستخدم","User permissions":"صلاحيات المستخدم","View":"عرض","Withdrawn students":"الطلاب المنسحبون",
 "Total collected":"المحصل","Total due":"المستحق","Remaining":"المتبقي","New receivable":"تسجيل دفعة جديدة","Edit":"تعديل","Statement":"كشف حساب","Grade summary":"ملخص المراحل الدراسية",
 "Add":"إضافة","Delete this item?":"حذف هذا العنصر؟",
})
AR.update({
 "(no bus number)":"(بدون رقم أتوبيس)","0 = same as the system font size":"0 = نفس حجم خط النظام","Academic terms":"الفصول الدراسية","All buses":"كل الأتوبيسات",
 "All payment methods":"كل طرق الدفع","All reports":"كل التقارير","All statuses":"كل الحالات","All terms":"كل الفصول","Appearance & formats":"المظهر والتنسيقات",
 "Applies to all amounts on screens, printouts and Excel exports.":"يُطبَّق على كل المبالغ في الشاشات والطباعة وملفات Excel.","Bus arrears":"متأخرات الأتوبيس",
 "Bus number":"رقم الأتوبيس","Bus payment arrears":"متأخرات سداد الأتوبيس","Bus review":"مراجعة الأتوبيس","Bus: all":"الأتوبيس: الكل","By bus number":"حسب رقم الأتوبيس",
 "By grade level":"حسب المرحلة الدراسية","Clear":"مسح","Count":"العدد","Dark / light mode":"الوضع الداكن / الفاتح","Date format":"تنسيق التاريخ","Days since start":"أيام منذ البدء",
 "Decimal places for amounts":"عدد الخانات العشرية للمبالغ","Filtered":"مفلتر","Font":"الخط","Later rows win. Hold Ctrl/Cmd to select several reports. Leave a row empty to ignore it.":"الصفوف اللاحقة لها الأولوية. اضغط Ctrl/Cmd لاختيار عدة تقارير. اترك الصف فارغاً لتجاهله.",
 "Latest receivables":"آخر التحصيلات","No bus":"بدون أتوبيس","No overdue bus balances.":"لا توجد أرصدة أتوبيس متأخرة.","Number & date formats":"تنسيق الأرقام والتواريخ",
 "Overrides (apply to selected reports, or all)":"استثناءات (تُطبَّق على تقارير محددة أو الكل)","Remaining bus balance":"المتبقي من الأتوبيس","Remaining other fees balance":"المتبقي من الرسوم الأخرى",
 "Remaining tuition balance":"المتبقي من المصروفات الدراسية","Reports font":"خط التقارير","Reports font size (px)":"حجم خط التقارير (بكسل)","Reports typography":"خطوط التقارير",
 "Size (px)":"الحجم (بكسل)","Students with balance":"طلاب عليهم رصيد","System font":"خط النظام","System font size (px)":"حجم خط النظام (بكسل)","System typography":"خطوط النظام",
 "Term":"الفصل الدراسي","Term number":"رقم الفصل","Total bus fees":"إجمالي رسوم الأتوبيس","Total expenses":"إجمالي المصروفات",
 # Payments -> Receivables (Arabic: التحصيل)
 "Receivables":"التحصيل","Receivables template":"نموذج التحصيل","New receivable":"تحصيل جديد","No receivables found.":"لا توجد تحصيلات.","No receivables in this period.":"لا توجد تحصيلات في هذه الفترة.",
 "Last receivable":"آخر تحصيل","Receivable deleted. The receipt number is free again.":"تم حذف التحصيل. رقم الإيصال أصبح متاحاً مجدداً.","Receivable details":"بيانات التحصيل","Receivable saved.":"تم حفظ التحصيل.",
 "Save receivable":"حفظ التحصيل","Edit receivable":"تعديل التحصيل","Fee collection":"تحصيل رسوم","Receivables list":"قائمة التحصيل","Expenses list":"قائمة المصروفات",
 "This student has receivables and cannot be deleted. Set the status to Withdrawn instead.":"لا يمكن حذف الطالب لوجود تحصيلات عليه. غيّر حالته إلى منسحب بدلاً من ذلك.",
 "This book has receivables and cannot be deleted. Deactivate it instead.":"لا يمكن حذف الدفتر لوجود تحصيلات عليه. قم بإيقافه بدلاً من ذلك.",
 "Existing receivables use receipt numbers outside this range.":"توجد تحصيلات بأرقام إيصالات خارج هذا النطاق.",
})

AR.update({
 # ---- phase 3: cashboxes, transfers, cash counts
 "Cashbox":"الخزينة","Cashboxes":"الخزائن","Cashbox transfers":"التحويلات بين الخزائن","Cashbox balances":"أرصدة الخزائن","Cashbox balances & ledgers":"أرصدة الخزائن وكشوفها",
 "Cashbox total":"إجمالي الخزائن","Cashier till":"خزينة كاشير","Main safe":"الخزينة الرئيسية","Bank account":"حساب بنكي","Wallet":"محفظة إلكترونية",
 "From cashbox":"من خزينة","To cashbox":"إلى خزينة","New transfer":"تحويل جديد","Edit transfer":"تعديل التحويل","No transfers yet.":"لا توجد تحويلات بعد.",
 "Transfer register":"سجل التحويلات","Total confirmed":"إجمالي المؤكد","Confirmed":"مؤكد","Pending":"قيد الانتظار","Rejected":"مرفوض","Confirm":"تأكيد","Reject":"رفض",
 "Reject this transfer?":"رفض هذا التحويل؟","Confirm / reject transfers":"تأكيد / رفض التحويلات","Decided by":"تم القرار بواسطة","Decision note":"ملاحظة القرار",
 "Transfer %(n)s confirmed.":"تم تأكيد التحويل %(n)s.","Transfer %(n)s rejected.":"تم رفض التحويل %(n)s.","Transfer %(n)s saved.":"تم حفظ التحويل %(n)s.",
 "Transfer %(n)s saved and waiting for confirmation.":"تم حفظ التحويل %(n)s وهو بانتظار التأكيد.","A rejected transfer cannot be edited.":"لا يمكن تعديل تحويل مرفوض.",
 "Choose two different cashboxes.":"اختر خزينتين مختلفتين.","The receiving cashbox %(b)s has already spent this money.":"الخزينة المستلمة %(b)s صرفت هذا المبلغ بالفعل.",
 "Transfers need confirmation by the receiving cashbox before they affect any balance.":"التحويلات تحتاج تأكيد الخزينة المستلمة قبل أن تؤثر على أي رصيد.",
 "Transfers need confirmation by the receiving user":"التحويلات تحتاج تأكيد المستخدم المستلم",
 "When on, a transfer only moves money once a responsible user of the receiving cashbox confirms it.":"عند التفعيل لا ينتقل المبلغ إلا بعد أن يؤكده أحد المسؤولين عن الخزينة المستلمة.",
 "When a cashbox would go negative":"عندما يصبح رصيد الخزينة سالباً","Block the operation":"منع العملية","Allow with a warning":"السماح مع تحذير",
 "Note: the balance of %(c)s is now negative.":"تنبيه: رصيد %(c)s أصبح سالباً.","Pending outgoing transfers":"تحويلات صادرة قيد الانتظار",
 "Created by":"أنشئ بواسطة","Reference":"المرجع","Responsible users":"المستخدمون المسؤولون","Code":"الكود","Default":"افتراضي",
 "Cash receivables collected by this cashier's user land here.":"التحصيلات النقدية لمستخدم هذا الكاشير تدخل هذه الخزينة.",
 "Non-cash receivables paid with this method land here.":"التحصيلات غير النقدية بهذه الطريقة تدخل هذه الخزينة.",
 "Optional. Empty = shared by all sections.":"اختياري. فارغ = مشتركة لكل الأقسام.",
 "Changing the opening balance changes every balance of this cashbox; it is recorded in the audit log.":"تغيير الرصيد الافتتاحي يغيّر كل أرصدة هذه الخزينة ويُسجَّل في سجل التدقيق.",
 "A cashbox with this name already exists.":"توجد خزينة بنفس الاسم.","Only a cash till or safe can belong to a cashier.":"لا يرتبط بالكاشير إلا خزينة نقدية أو خزينة رئيسية.",
 "A cash box cannot receive non-cash payment methods.":"الخزينة النقدية لا تستقبل طرق الدفع غير النقدية.",
 "Each cashier has a till cashbox; set its opening balance in Settings → Cashboxes.":"لكل كاشير خزينة؛ اضبط رصيدها الافتتاحي من الإعدادات ← الخزائن.",
 "Non-cash methods get their own cashbox (bank / wallet); set its opening balance in Settings → Cashboxes.":"الطرق غير النقدية لها خزينة خاصة (بنك / محفظة)؛ اضبط رصيدها الافتتاحي من الإعدادات ← الخزائن.",
 "No cashboxes defined yet. Add them in Settings → Cashboxes.":"لا توجد خزائن بعد. أضفها من الإعدادات ← الخزائن.","No cashbox found. Add cashboxes in Settings.":"لا توجد خزينة. أضف الخزائن من الإعدادات.",
 "Total of active cashboxes":"إجمالي الخزائن النشطة","Ledger":"كشف الحساب","Include inactive":"تضمين غير النشطة","Balance at":"الرصيد في تاريخ",
 "Paid from cashbox":"صُرف من خزينة","Issued from cashbox":"صُرفت من خزينة","Cash returned to the cashbox":"النقدية المرتجعة للخزينة",
 "Where the money was received. Empty = automatic.":"الخزينة التي استلمت المبلغ. فارغ = تلقائي.","Automatic":"تلقائي",
 "Leave empty: cash goes to the collector's till, other methods to their account.":"اتركه فارغاً: النقدي لخزينة المحصّل وباقي الطرق لحساباتها.",
 "Select the cash box (till or safe) that paid in cash.":"اختر الخزينة النقدية التي دفعت المبلغ.",
 "Legacy views (same money, grouped as before)":"العرض القديم (نفس المبالغ مجمّعة كما كانت)",
 "The amount leaves the cashbox balance now. The custodian settles it later by recording expenses and returning any unused cash.":"يُخصم المبلغ من الخزينة الآن، ويسوّيه المستلم لاحقاً بتسجيل المصروفات وإرجاع الباقي.",
 # cash count / closing
 "Cash count & closing":"الجرد والإقفال اليومي","Count & close day":"جرد وإقفال اليوم","Close day":"إقفال اليوم","Expected balance":"الرصيد الدفتري المتوقع","Counted cash":"النقدية المجرودة",
 "Difference":"الفرق","Reason for the difference":"سبب الفرق","Shortage":"عجز","Overage":"زيادة","Shortage: %(a)s":"عجز: %(a)s","Overage: %(a)s":"زيادة: %(a)s",
 "No difference":"بدون فرق","Net difference":"صافي الفروق","Closings":"عدد الإقفالات","Closed":"مُقفل","Reopened":"أعيد فتحه","Closed by":"أقفله","Reopened by":"أعاد فتحه",
 "Closed today":"مُقفل اليوم","Last closing":"آخر إقفال","Reopen day":"إعادة فتح اليوم","Reopen a closed day":"إعادة فتح يوم مُقفل","Reopen reason":"سبب إعادة الفتح",
 "Reason for reopening":"سبب إعادة الفتح","Enter the reason for reopening.":"اكتب سبب إعادة الفتح.","Explain the shortage / overage.":"اذكر سبب العجز / الزيادة.",
 "You cannot close a future day.":"لا يمكن إقفال يوم في المستقبل.","This day is already closed for this cashbox.":"هذا اليوم مُقفل بالفعل لهذه الخزينة.",
 "Day %(d)s closed for %(b)s.":"تم إقفال يوم %(d)s لخزينة %(b)s.","Day %(d)s reopened for %(b)s.":"تمت إعادة فتح يوم %(d)s لخزينة %(b)s.",
 "Note: %(d)s is still closed, so earlier days stay locked until it is reopened too.":"تنبيه: يوم %(d)s ما زال مُقفلاً، لذا تظل الأيام السابقة مقفلة حتى يُعاد فتحه.",
 "Count by denomination (optional)":"الجرد حسب الفئات (اختياري)","Opening / closing history":"سجل الفتح والإقفال","Day summary":"ملخص اليوم","Day sheet":"كشف اليوم",
 "Closing locks the day: receivables, expenses and transfers on or before this date can no longer be added or changed for this cashbox unless the day is reopened.":"الإقفال يقفل اليوم: لا يمكن إضافة أو تعديل تحصيلات أو مصروفات أو تحويلات لهذه الخزينة في هذا التاريخ أو قبله إلا بعد إعادة فتح اليوم.",
 "Cashbox %(b)s is closed up to %(d)s. Reopen that day first.":"الخزينة %(b)s مُقفلة حتى %(d)s. أعد فتح ذلك اليوم أولاً.",
 "Cash count adjustment":"تسوية جرد","Count adjustments":"تسويات الجرد","Post cash-count differences to the cashbox":"ترحيل فروق الجرد إلى الخزينة",
 "A shortage or overage found at closing adjusts the book balance to the counted cash.":"العجز أو الزيادة عند الإقفال يعدّل الرصيد الدفتري ليساوي النقدية المجرودة.",
 "Cash count differences":"فروق الجرد","Money in":"المقبوضات","Money out":"المدفوعات","Previous day":"اليوم السابق","Next day":"اليوم التالي",
 "Transfers & advances":"التحويلات والسلف","Cashier signature":"توقيع الكاشير","Reviewed by":"راجعه","Cashier day sheet":"كشف يومية الكاشير",
 "Cashier performance":"أداء الكاشير","By cashier":"حسب الكاشير","By day":"حسب اليوم","Active days":"أيام العمل","Average receipt":"متوسط الإيصال",
 # locked period / security
 "Cash control & security":"الرقابة النقدية والأمان","Locked period: no changes on or before":"فترة مقفلة: لا تعديل في هذا التاريخ أو قبله",
 "Entries dated on or before this date cannot be added, edited or deleted without the 'Edit locked period' permission.":"لا يمكن إضافة أو تعديل أو حذف القيود في هذا التاريخ أو قبله إلا بصلاحية \"تعديل الفترة المقفلة\".",
 "Entries on or before %(d)s are locked (Settings → Cash control).":"القيود في %(d)s أو قبله مقفلة (الإعدادات ← الرقابة النقدية).",
 "Edit entries in a locked period":"تعديل القيود في فترة مقفلة","Sign out after inactivity (minutes, 0 = never)":"تسجيل الخروج بعد عدم النشاط (دقائق، 0 = أبداً)",
 "Automatic daily backup":"نسخ احتياطي يومي تلقائي","Automatic backups to keep":"عدد النسخ التلقائية المحفوظة",
 "You were signed out after a period of inactivity.":"تم تسجيل خروجك بعد فترة من عدم النشاط.","Please change your password before continuing.":"يرجى تغيير كلمة المرور قبل المتابعة.",
 "For security, please change your password before continuing.":"لأمانك، يرجى تغيير كلمة المرور قبل المتابعة.","Must change password at next sign-in":"يجب تغيير كلمة المرور عند الدخول التالي",
 "Too many failed sign-in attempts. Try again in 15 minutes.":"محاولات دخول فاشلة كثيرة. حاول مرة أخرى بعد 15 دقيقة.",
 # audit
 "Audit log":"سجل التدقيق","Action":"الإجراء","Record":"السجل","Record type":"نوع السجل","Changes":"التغييرات","IP address":"عنوان IP","Search":"بحث",
 # sections / access
 "Section":"القسم","Sections":"الأقسام","Learning sections":"الأقسام التعليمية","All sections":"كل الأقسام","Default section":"القسم الافتراضي","Default for new students":"افتراضي للطلاب الجدد",
 "Sees every section, now and in the future.":"يرى كل الأقسام الحالية والمستقبلية.","Used for new students and when the section switch is hidden.":"يُستخدم للطلاب الجدد وعند إخفاء اختيار القسم.",
 "The default section must be one of the user's sections.":"يجب أن يكون القسم الافتراضي من أقسام المستخدم.","You cannot use this section.":"لا يمكنك استخدام هذا القسم.",
 "Hide academic year":"إخفاء العام الدراسي","Hide term":"إخفاء الفصل الدراسي","Hide section":"إخفاء القسم","Data scope & display":"نطاق البيانات والعرض",
 "Hidden switches disappear from filters, labels and columns; the active year / term / the default section are applied in the background.":"الاختيارات المخفية تختفي من الفلاتر والعناوين والأعمدة، ويُطبَّق العام / الفصل الحالي والقسم الافتراضي في الخلفية.",
 "Check the section settings.":"راجع إعدادات الأقسام.","Fee schedules":"جداول الرسوم","Pre-filled from the fee schedule":"تمت التعبئة من جدول الرسوم",
 "Pre-filled from the grade default":"تمت التعبئة من افتراضي المرحلة","General / shared":"عام / مشترك","Empty = general / shared":"فارغ = عام / مشترك",
 "Split by section":"تقسيم حسب القسم","Include general expenses":"تضمين المصروفات العامة",
 # dashboard
 "Dashboard widgets":"عناصر لوحة التحكم","Widget":"العنصر","Role default":"افتراضي الدور","This user":"هذا المستخدم","Use role default":"افتراضي الدور","Allow":"سماح","Deny":"منع",
 "Allowed":"مسموح","Not allowed":"غير مسموح","Today":"اليوم","Week":"الأسبوع","Year":"السنة","Refresh":"تحديث","Retry":"إعادة المحاولة",
 "Could not load this widget.":"تعذر تحميل هذا العنصر.","No data for this period.":"لا توجد بيانات لهذه الفترة.","This month":"هذا الشهر","Previous month":"الشهر السابق",
 "Change":"التغيير","Net":"الصافي","Today's receipts":"تحصيلات اليوم","Today's expenses":"مصروفات اليوم","Today's receipts and expenses":"تحصيلات ومصروفات اليوم",
 "Month to date vs previous month":"الشهر حتى اليوم مقابل الشهر السابق","Collections vs expenses trend":"اتجاه التحصيلات مقابل المصروفات","Collections vs expenses":"التحصيلات مقابل المصروفات",
 "Revenue by fee category":"الإيرادات حسب فئة الرسوم","Collection rate per grade":"نسبة التحصيل لكل مرحلة","Collection rate per section":"نسبة التحصيل لكل قسم",
 "Bus summary":"ملخص الأتوبيس","Arrears ageing":"أعمار المتأخرات","Bus fees due":"رسوم الأتوبيس المستحقة","Bus fees collected":"رسوم الأتوبيس المحصلة","buses":"أتوبيسات",
 "Balances, rates and arrears are cumulative; flows use the period.":"الأرصدة والنسب والمتأخرات تراكمية، والحركات حسب الفترة المختارة.",
 "Financial summary":"الملخص المالي","Top students with the highest balances":"الطلاب الأعلى رصيداً مستحقاً","period":"الفترة","days":"يوم","students":"طالب","selected":"محدد",
 # reports
 "Ageing":"العمر","Ageing (days since last payment)":"العمر (أيام منذ آخر سداد)","Revenue item":"بند الإيراد","Revenue items":"بنود الإيراد","Linked revenue items":"بنود الإيراد المرتبطة",
 "Revenue links":"ربط المصروفات بالإيرادات","Revenue vs expenses":"الإيرادات مقابل المصروفات","Revenue vs linked expenses":"الإيرادات مقابل المصروفات المرتبطة",
 "Linked expenses":"المصروفات المرتبطة","Expenses not linked to a revenue item":"مصروفات غير مرتبطة ببند إيراد","Not linked":"غير مرتبط","Margin":"الهامش","Margin %":"الهامش %",
 "Grand total":"الإجمالي العام","Comparison":"مقارنة","Budget":"الموازنة","Actual":"الفعلي","Variance":"الانحراف","Used %":"نسبة الاستخدام %","Usage":"نسبة الاستخدام","Budget vs actual":"الموازنة مقابل الفعلي",
 "Monthly budget":"الموازنة الشهرية","Expense categories only. 0 = no budget.":"لفئات المصروفات فقط. 0 = بدون موازنة.",
 "Link expense categories / items to revenue items in Settings → Revenue links.":"اربط فئات / بنود المصروفات ببنود الإيراد من الإعدادات ← ربط المصروفات بالإيرادات.",
 "Link each kind of spending to the revenue item it serves (e.g. Bus fuel → Bus fees). A new expense takes the item's link first, then the category's link; it can always be changed on the expense. Expenses without a link are shown as 'not linked' in the Income & expenses report.":"اربط كل نوع إنفاق ببند الإيراد الذي يخدمه (مثل: وقود الأتوبيس ← رسوم الأتوبيس). يأخذ المصروف الجديد ربط البند أولاً ثم ربط الفئة، ويمكن تغييره دائماً من المصروف. المصروفات غير المرتبطة تظهر كـ\"غير مرتبطة\" في تقرير الإيرادات والمصروفات.",
 "Assign a revenue item to existing expenses":"تعيين بند إيراد للمصروفات الحالية","Only expenses without a revenue item":"فقط المصروفات بدون بند إيراد",
 "Revenue item to assign":"بند الإيراد المطلوب","Use each expense's default from the links":"استخدام الافتراضي لكل مصروف حسب الربط","This revenue item":"هذا البند",
 "Remove the revenue item":"إزالة بند الإيراد","Choose the revenue item.":"اختر بند الإيراد.","%(n)s expenses updated.":"تم تحديث %(n)s مصروف.","Expenses that will change":"المصروفات التي ستتغير",
 "Default from the expense item":"افتراضي من بند المصروف","Preview":"معاينة","Apply this change?":"تطبيق هذا التغيير؟","Old value":"القيمة القديمة","New value":"القيمة الجديدة",
 # expenses / receivables
 "Number":"الرقم","Number or description":"الرقم أو الوصف","Item":"البند","Attachments":"المرفقات","Invoice / receipt (PDF or image)":"الفاتورة / الإيصال (PDF أو صورة)",
 "Only PDF, JPG, PNG or WEBP files are allowed.":"يُسمح فقط بملفات PDF أو JPG أو PNG أو WEBP.","The file is larger than 5 MB.":"حجم الملف أكبر من 5 ميجابايت.",
 "VAT included":"ضريبة القيمة المضافة (ضمن المبلغ)","VAT cannot exceed the amount.":"لا يمكن أن تتجاوز الضريبة المبلغ.",
 "Void":"إلغاء","VOID":"ملغى","void":"ملغى","Valid":"سارٍ","Void reason":"سبب الإلغاء","Void receivables":"إلغاء التحصيلات","This receivable is void":"هذا التحصيل ملغى",
 "Enter the reason for voiding.":"اكتب سبب الإلغاء.","A void receivable cannot be edited.":"لا يمكن تعديل تحصيل ملغى.",
 "Void this receivable? It will no longer count in any balance.":"إلغاء هذا التحصيل؟ لن يُحتسب في أي رصيد.",
 "Receivable voided. The receipt number stays used; the amount no longer counts.":"تم إلغاء التحصيل. يبقى رقم الإيصال مستخدماً ولا يُحتسب المبلغ.",
 "A4":"A4","Half page":"نصف صفحة","Amount due":"المبلغ المستحق","Search by name, ID or phone":"بحث بالاسم أو الرقم أو الهاتف","Search…":"بحث…","Close":"إغلاق",
 # statements / letters
 "Statements":"كشوف الحساب","Fees due letter":"خطاب مطالبة بالرسوم","Fees due letters":"خطابات المطالبة بالرسوم","Dear":"السيد/ة","Finance office":"الإدارة المالية",
 "Message to the guardian":"رسالة لولي الأمر","Copy":"نسخ","Copied":"تم النسخ","Family balance":"رصيد الأسرة","Siblings (same guardian phone)":"الإخوة (نفس هاتف ولي الأمر)",
 "Please settle the amount at the school's finance office. Thank you for your cooperation.":"يرجى سداد المبلغ لدى الإدارة المالية بالمدرسة. شكراً لتعاونكم.",
 "Dear %(g)s, the outstanding balance of %(s)s (%(c)s) is %(a)s %(cur)s. Thank you. %(school)s":"السيد/ة %(g)s، الرصيد المستحق على %(s)s (%(c)s) هو %(a)s %(cur)s. شكراً لكم. %(school)s",
 "We kindly remind you that the following fees for %(name)s (%(grade)s) are still outstanding.":"نود تذكيركم بأن الرسوم التالية للطالب/ة %(name)s (%(grade)s) ما زالت مستحقة.",
 "Students of the current filter with an outstanding balance (at most 300). Each student prints on its own page.":"طلاب الفلتر الحالي الذين عليهم رصيد مستحق (300 بحد أقصى). كل طالب يُطبع في صفحة مستقلة.",
 "The term does not belong to the student's academic year.":"الفصل الدراسي لا يتبع العام الدراسي للطالب.","Grade":"المرحلة",
 # bulk update
 "Bulk update students":"تعديل جماعي للطلاب","Bulk update — preview":"تعديل جماعي — معاينة","Field to change":"الحقل المطلوب تعديله","Choose the field to change.":"اختر الحقل المطلوب تعديله.",
 "Choose a value.":"اختر قيمة.","Select at least one student.":"اختر طالباً واحداً على الأقل.","Select all on this page":"تحديد كل الصفحة","All filtered results":"كل نتائج الفلتر",
 "Select all":"تحديد الكل","Students affected":"الطلاب المتأثرون","already have this value":"لديهم هذه القيمة بالفعل","Skipped (validation)":"تم تخطيهم (تحقق)",
 "Confirm and apply":"تأكيد وتطبيق","Add a fee to each student":"إضافة رسوم لكل طالب","Choose a fee item, an amount above zero and a date.":"اختر بند رسوم ومبلغاً أكبر من صفر وتاريخاً.",
 "Nothing to apply. Start again from the Students screen.":"لا يوجد ما يُطبَّق. ابدأ من جديد من شاشة الطلاب.","Last bulk operation":"آخر تعديل جماعي","Undo":"تراجع",
 "Undo the last bulk operation?":"التراجع عن آخر تعديل جماعي؟","Only the last bulk operation can be undone.":"يمكن التراجع عن آخر تعديل جماعي فقط.",
 "%(n)s students updated. You can undo this operation from the Students screen.":"تم تحديث %(n)s طالب. يمكنك التراجع من شاشة الطلاب.",
 "%(s)s outside your sections were left unchanged.":"%(s)s خارج أقسامك لم يتم تعديلهم.","Bulk operation undone: %(n)s students restored.":"تم التراجع عن التعديل الجماعي: استُعيد %(n)s طالب.",
 "Yes":"نعم","No":"لا",
})


# ---- phase 4: term rollover, term ledgers, annual statement, required fields, student number, sorting ----
AR.update({
 "%(k)s kept because receivables or other fees were already recorded on them.":"تم الإبقاء على %(k)s لأنه سُجّل عليها تحصيل أو رسوم أخرى.",
 "A separate account is opened for the new term with every amount at zero. The old term's account is not touched.":"يُفتح حساب مستقل للفصل الدراسي الجديد وكل المبالغ فيه صفر. حساب الفصل الدراسي القديم لا يتغير.",
 "A separate account is opened for the new term with the same tuition, bus fee and other fees. Discounts and receivables are not copied.":"يُفتح حساب مستقل للفصل الدراسي الجديد بنفس المصروفات الدراسية ورسوم الأتوبيس والرسوم الأخرى. لا تُنسخ الخصومات ولا التحصيلات.",
 "Add the new term in Settings first":"أضف الفصل الدراسي الجديد من الإعدادات أولاً",
 "Allocations (at least one amount)":"التوزيع (مبلغ واحد على الأقل)",
 "Always required":"إجباري دائماً",
 "Annual balance":"الرصيد السنوي",
 "Annual statement":"كشف الحساب السنوي",
 "Annual total":"الإجمالي السنوي",
 "By section":"حسب القسم",
 "Choose a transfer mode.":"اختر طريقة النقل.",
 "Choose the source term and the target term.":"اختر الفصل الدراسي المصدر والفصل الدراسي الهدف.",
 "Copy students from one term to another. Choose what happens to each student's account (ledger), filter the students, preview, then confirm. Students already in the target term are skipped, so running it twice is safe.":"انسخ الطلاب من فصل دراسي إلى آخر. اختر ماذا يحدث لحساب كل طالب، وحدد الطلاب بالفلاتر، ثم راجع المعاينة وأكّد. الطالب الموجود بالفعل في الفصل الدراسي الهدف يتم تخطيه، لذلك التشغيل مرتين آمن.",
 "Default section for new students":"القسم الافتراضي للطلاب الجدد",
 "Details":"التفاصيل",
 "Fees copied":"الرسوم المنسوخة",
 "Fees, receivables and the balance of this ledger are the same in all these terms.":"الرسوم والتحصيلات ورصيد هذا الحساب واحدة في كل هذه الفصول الدراسية.",
 "Field":"الحقل",
 "Filled automatically with the next number; you can change it.":"يُملأ تلقائياً بالرقم التالي، ويمكنك تغييره.",
 "From term":"من الفصل الدراسي",
 "Grade, then name":"الصف ثم الاسم",
 "Independent ledger":"حساب مستقل",
 "Independent ledger of this term":"حساب مستقل خاص بهذا الفصل الدراسي",
 "Keep the existing (shared) ledger":"الإبقاء على نفس الحساب (حساب مشترك)",
 "Ledger opened by":"طريقة فتح الحساب",
 "Ledger total":"إجمالي الحساب",
 "Matching students":"الطلاب المطابقون",
 "New ledger with the fees copied":"حساب جديد مع نسخ الرسوم فقط",
 "New ledger with zero amounts":"حساب جديد بمبالغ صفرية",
 "New ledgers":"الحسابات الجديدة",
 "No ledger in this academic year.":"لا يوجد حساب في هذا العام الدراسي.",
 "No rollovers yet.":"لم يتم أي ترحيل بعد.",
 "Nothing to copy.":"لا يوجد ما يُنسخ.",
 "Pre-selected on Add new student (a user's own default section wins when set). The student number is filled automatically with the next free number.":"يُختار تلقائياً عند إضافة طالب جديد (القسم الافتراضي الخاص بالمستخدم له الأولوية إن وُجد). رقم الطالب يُملأ تلقائياً بالرقم التالي المتاح.",
 "Previous rollovers":"عمليات الترحيل السابقة",
 "Receipt voucher (receivable) form":"نموذج سند القبض (التحصيل)",
 "Required":"إجباري",
 "Required field":"حقل إجباري",
 "Required fields":"الحقول الإجبارية",
 "Rolled over from":"مُرحّل من",
 "Rollover":"ترحيل",
 "Rollover done: %(n)s students copied to %(t)s, %(s)s skipped.":"تم الترحيل: نُسخ %(n)s طالب إلى %(t)s، وتم تخطي %(s)s.",
 "Rollover undone: %(n)s removed.":"تم التراجع عن الترحيل: حُذف %(n)s.",
 "Run the rollover":"تنفيذ الترحيل",
 "Shared ledger":"حساب مشترك",
 "Shared ledger (counted once)":"حساب مشترك (يُحسب مرة واحدة)",
 "Shared ledgers":"الحسابات المشتركة",
 "Skipped":"تم تخطيه",
 "Skipped (already there)":"تم تخطيه (موجود بالفعل)",
 "Skipped students":"الطلاب الذين تم تخطيهم",
 "Sort by":"ترتيب حسب",
 "Start date in the new term":"تاريخ البداية في الفصل الدراسي الجديد",
 "Student form":"نموذج الطالب",
 "Student saved with number %(code)s. You can now add other fees below.":"تم حفظ الطالب برقم %(code)s. يمكنك الآن إضافة الرسوم الأخرى بالأسفل.",
 "Students copied":"الطلاب المنسوخون",
 "Summary by ledger":"ملخص حسب الحساب",
 "Term ledger":"حساب الفصل الدراسي",
 "Term ledgers":"حسابات الفصول الدراسية",
 "Term rollover":"ترحيل الطلاب بين الفصول الدراسية",
 "Term rollover (copy students to another term)":"ترحيل الطلاب (نسخ الطلاب إلى فصل دراسي آخر)",
 "Term statement":"كشف حساب الفصل الدراسي",
 "Terms and date":"الفصول الدراسية والتاريخ",
 "The student appears in the new term with the same account: fees, discounts, receivables and balance stay exactly as they are.":"يظهر الطالب في الفصل الدراسي الجديد بنفس الحساب: الرسوم والخصومات والتحصيلات والرصيد تبقى كما هي تماماً.",
 "The target term must be different from the source term.":"يجب أن يكون الفصل الدراسي الهدف مختلفاً عن الفصل الدراسي المصدر.",
 "This field is required.":"هذا الحقل إجباري.",
 "This receipt book is full.":"دفتر الإيصالات هذا ممتلئ.",
 "This student number is already used in this term.":"رقم الطالب هذا مستخدم بالفعل في هذا الفصل الدراسي.",
 "Tick the confirmation box first.":"ضع علامة في مربع التأكيد أولاً.",
 "Ticked fields are required (marked with a red * on the form and checked when saving). Locked fields are always required. When an optional field is left empty, the value in the last column is used.":"الحقول المعلَّمة إجبارية (تظهر بعلامة * حمراء في النموذج ويتم التحقق منها عند الحفظ). الحقول المقفلة إجبارية دائماً. إذا تُرك حقل اختياري فارغاً تُستخدم القيمة الموجودة في العمود الأخير.",
 "To term":"إلى الفصل الدراسي",
 "Transfer mode":"طريقة النقل",
 "Tuition":"المصروفات الدراسية",
 "Undo this rollover? Ledgers that already have receivables are kept.":"التراجع عن هذا الترحيل؟ الحسابات التي سُجّل عليها تحصيل سيتم الإبقاء عليها.",
 "Undone":"تم التراجع",
 "Used as the enrollment date of new ledgers and the date of copied fees.":"يُستخدم كتاريخ التحاق للحسابات الجديدة وتاريخ للرسوم المنسوخة.",
 "When empty":"عند تركه فارغاً",
 "Which students":"أي الطلاب",
 "Will be copied":"سيتم نسخهم",
 "active term":"الفصل الدراسي الحالي",
 "already in the target term":"موجود بالفعل في الفصل الدراسي الهدف",
 "automatic":"تلقائي",
 "current year":"العام الحالي",
 "default section":"القسم الافتراضي",
 "empty = all":"فارغ = الكل",
 "enrollment date":"تاريخ الالتحاق",
 "first cash method":"أول طريقة دفع نقدية",
 "next free number":"الرقم التالي المتاح",
 "next free number in the book":"الرقم التالي المتاح في الدفتر",
 "one account for all these terms":"حساب واحد لكل هذه الفصول الدراسية",
 "only checked when the bus is on":"يُتحقق منه فقط عند تفعيل الأتوبيس",
 "student number appears twice in the source term":"رقم الطالب مكرر في الفصل الدراسي المصدر",
 "term ledgers":"حسابات فصول دراسية",
 "today":"اليوم",
 "your active book":"دفترك النشط",
 "I confirm copying the selected students (%(n)s) to the target term.":"أؤكد نسخ الطلاب المحددين (%(n)s) إلى الفصل الدراسي الهدف.",
})

# ---- phase 5: bus discount, colour themes, uploaded fonts ----
AR.update({
 "Accent colour":"اللون المميز",
 "Add font":"إضافة الخط",
 "Bus discount":"خصم الأتوبيس",
 "Choose valid colours.":"اختر ألواناً صحيحة.",
 "Colour theme":"ألوان القوائم (الثيم)",
 "Custom colours":"ألوان مخصصة",
 "Custom fonts":"الخطوط المضافة",
 "Font added. Choose it below as the system or reports font.":"تمت إضافة الخط. اختره بالأسفل كخط للنظام أو للتقارير.",
 "Font file (TTF, OTF, WOFF, WOFF2)":"ملف الخط (TTF أو OTF أو WOFF أو WOFF2)",
 "Font name":"اسم الخط",
 "Graphite":"رمادي داكن",
 "Green":"أخضر",
 "Light menu":"قائمة فاتحة",
 "Maroon":"عنابي",
 "Menu background":"خلفية القائمة",
 "Menu text":"نص القائمة",
 "Navy (default)":"كحلي (الافتراضي)",
 "Net bus fee":"صافي رسوم الأتوبيس",
 "No custom fonts yet.":"لا توجد خطوط مضافة بعد.",
 "Only TTF, OTF, WOFF or WOFF2 font files are allowed.":"مسموح فقط بملفات الخطوط TTF أو OTF أو WOFF أو WOFF2.",
 "Purple":"بنفسجي",
 "Teal":"أزرق مخضر",
 "The bus discount cannot exceed the bus fee.":"لا يمكن أن يزيد خصم الأتوبيس عن رسوم الأتوبيس.",
 "The change is previewed on the menu right away; press Save to keep it.":"يظهر التغيير على القائمة فوراً للمعاينة، اضغط حفظ لتثبيته.",
 "This file is not a valid font.":"هذا الملف ليس خطاً صحيحاً.",
 "Tuition discount":"خصم المصروفات الدراسية",
 "Up to 5 MB. The font is saved inside the database, so backups include it. After adding it, choose it below as the system font, the reports font or for selected reports.":"حتى 5 ميجابايت. يُحفظ الخط داخل قاعدة البيانات فيكون ضمن النسخ الاحتياطية. بعد إضافته اختره بالأسفل كخط للنظام أو للتقارير أو لتقارير محددة.",
 "menus and accent colour, for your account only":"ألوان القوائم واللون المميز، لحسابك فقط",
})

<<<<<<< HEAD
AR.update({
 "Lock sign-in after too many wrong passwords":"قفل تسجيل الدخول بعد كثرة المحاولات الخاطئة",
 "The address that failed is blocked for 15 minutes.":"يتم حظر الجهاز الذي أخطأ لمدة 15 دقيقة.",
 "Wrong attempts allowed before the lock":"عدد المحاولات الخاطئة المسموحة قبل القفل",
 "Allow deleting receivables":"السماح بحذف التحصيلات",
 "When off, receivables can only be voided, so a receipt number is never used twice. The receipt book and number of a saved receivable cannot be changed.":"عند الإيقاف يمكن إلغاء التحصيل فقط دون حذفه، فلا يُستخدم رقم الإيصال مرتين. ولا يمكن تغيير دفتر الإيصالات أو رقم الإيصال لتحصيل محفوظ.",
 "Deleting receivables is turned off in Settings. Void the receivable instead.":"حذف التحصيلات غير مسموح به من الإعدادات. قم بإلغاء التحصيل بدلاً من ذلك.",
})


AR.update({
 "Browser tab icon (favicon)":"أيقونة تبويب المتصفح",
 "Icon image (PNG, ICO or JPG)":"صورة الأيقونة (PNG أو ICO أو JPG)",
 "Upload icon":"رفع الأيقونة",
 "A square image works best, up to 512 KB. It is saved inside the database, so backups include it.":"يُفضّل صورة مربعة بحجم لا يتجاوز 512 كيلوبايت. تُحفظ داخل قاعدة البيانات، لذلك تشملها النسخ الاحتياطية.",
 "The image is larger than 512 KB.":"حجم الصورة أكبر من 512 كيلوبايت.",
 "This file is not a PNG, ICO or JPG image.":"هذا الملف ليس صورة PNG أو ICO أو JPG.",
})

# admission name
AR.update({"Admission date": "تاريخ القبول"})
AR.update({"Student details": "بيانات الطلاب", "Age": "العمر", "Terms attended": "الفصول الدراسية", "Both terms": "الفصلان", "All terms": "كل الفصول", "Record created": "تاريخ إدخال السجل"})
AR.update({"Student details": "بيانات الطالب", "Terms attended": "الفصول الدراسية", "Record created": "تاريخ إدخال السجل", "Student": "الطالب", "Guardian": "ولي الأمر", "Dates and terms": "التواريخ والفصول", "Bus": "الأتوبيس"})



=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
def used_strings():
    pats = [re.compile(r"""\{%\s*trans\s+(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')"""),
            re.compile(r"""\b_\(\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')\s*\)""")]
    out = set()
    perm_txt = (ROOT / "core/permissions.py").read_text(encoding="utf8")
    out |= set(re.findall(r'\("([A-Z][^"]+)", (?:crud|single)\(', perm_txt))           # matrix row labels
    out |= set(re.findall(r'^    \("([A-Z][A-Za-z ]+)", \[$', perm_txt, re.M))          # matrix section titles
    for f in list(ROOT.glob("templates/**/*.html")) + [p for p in ROOT.glob("*/*.py") if "migrations" not in str(p)]:
        for line in f.read_text(encoding="utf8").splitlines():
            for pat in pats:
                for m in pat.finditer(line):
                    out.add(m.group(1) or m.group(2))
    return out

def main():
    po = polib.POFile()
    po.metadata = {"Content-Type": "text/plain; charset=UTF-8", "Language": "ar",
                   "Plural-Forms": "nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 ? 4 : 5);"}
    for k, v in sorted(AR.items()):
        po.append(polib.POEntry(msgid=k, msgstr=v))
    d = ROOT / "locale/ar/LC_MESSAGES"; d.mkdir(parents=True, exist_ok=True)
    po.save(str(d / "django.po")); po.save_as_mofile(str(d / "django.mo"))
    missing = sorted(s for s in used_strings() if s not in AR)
    print(f"{len(AR)} translations compiled.")
    if missing:
        print("UNTRANSLATED (falls back to English):"); [print("  -", m) for m in missing]

if __name__ == "__main__":
    main()
