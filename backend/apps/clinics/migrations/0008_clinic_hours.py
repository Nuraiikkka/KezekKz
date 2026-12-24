from django.db import migrations

from apps.clinics.demo_translations import CLINIC, HOURS_RU, OLD_HOURS_RU


def fix(apps, schema_editor):
    Clinic = apps.get_model("clinics", "Clinic")
    for clinic in Clinic.objects.filter(slug="pilot-clinic", hours=OLD_HOURS_RU):
        clinic.hours = HOURS_RU
        translations = dict(clinic.translations or {})
        for lang, values in CLINIC.items():
            merged = dict(translations.get(lang, {}))
            merged["hours"] = values["hours"]
            translations[lang] = merged
        clinic.translations = translations
        clinic.save(update_fields=["hours", "translations"])


class Migration(migrations.Migration):
    dependencies = [("clinics", "0007_translations")]

    operations = [migrations.RunPython(fix, migrations.RunPython.noop)]
