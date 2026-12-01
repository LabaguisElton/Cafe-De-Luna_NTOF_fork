"""Create the administrator explicitly requested for this project.

Existing usernames are preserved; rerunning migrations never resets passwords.
"""

from django.contrib.auth.hashers import make_password
from django.db import migrations


def create_requested_admin(apps, schema_editor):
    User = apps.get_model("auth", "User")
    user, created = User.objects.using(schema_editor.connection.alias).get_or_create(
        username="x",
        defaults={
            "password": make_password("123"),
            "first_name": "Luna",
            "is_active": True,
            "is_staff": True,
            "is_superuser": True,
            "email": "",
        },
    )
    if not created and not user.is_superuser:
        print(
            "The username x already belongs to an existing account. It was preserved; create"
            " another administrator with createsuperuser."
        )


class Migration(migrations.Migration):
    dependencies = [("cafe", "0008_barista_pick")]
    operations = [migrations.RunPython(create_requested_admin, migrations.RunPython.noop)]
