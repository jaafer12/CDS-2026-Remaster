# Conflict: Desert Storm 1 & 2 — 2026 Remaster Hub

<div dir="rtl">

أداة تشغيل عربية وتحسينات لـ **Conflict: Desert Storm** بجزأيها على Windows 10 و11.

> **ملاحظة:** هذا المستودع لا يحتوي على ملفات اللعبة. تحتاج نسختك الخاصة من اللعبة.

## ما فيه
- أداة التشغيل (`CDS_2026_Launcher.pyw` + `launcher_assets/`): الإعدادات، ReShade، النسخ الاحتياطي للحفظ، اللعب الجماعي، البث، لقطات الشاشة.
- الترجمة الحية (`CDS_Live_Subtitles.pyw`).
- سكربتات ملف التنصيب (`build_installer.ps1`, `installer/`).
- أدوات الترجمة والفيديو (`fmv_work/*.py`).

## التحديثات
زر **«التحديثات»** في أداة التشغيل يتحقق من آخر إصدار في [Releases](../../releases)، ويحمّل
`CDS_2026_Update.zip` ويثبّته ثم يعيد تشغيل الأداة. التحديث يشمل الأداة والإعدادات فقط، ولا يغيّر ملفات اللعبة أو الحفظ.

## نشر إصدار جديد (للمطوّر)
1. اكتب التغييرات في `installer/release_notes.txt`، سطر لكل تغيير.
2. شغّل:
   ```powershell
   .\build_installer.ps1 -Publish -NoInstaller
   ```
   (احذف `-NoInstaller` لبناء ملف التنصيب الكامل أيضًا.)
3. ارفع الكود: `git add -A; git commit -m "..."; git push`

</div>
