from django.db import migrations


def remove_markup_names(apps, schema_editor):
    Patient = apps.get_model("appointments", "Patient")
    for patient in Patient.objects.all():
        if "<" in patient.full_name or ">" in patient.full_name:
            patient.delete()


class Migration(migrations.Migration):
    dependencies = [("appointments", "0012_familymember_birth_optional")]
    operations = [migrations.RunPython(remove_markup_names, migrations.RunPython.noop)]
