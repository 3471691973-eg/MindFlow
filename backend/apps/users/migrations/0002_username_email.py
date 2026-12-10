from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import migrations, models


def backfill_usernames(apps, schema_editor):
    User = apps.get_model("users", "User")
    for user in User.objects.all():
        raw = (user.email.split("@", 1)[0] if user.email else f"user{user.pk}")
        base = (raw or f"user{user.pk}").strip().lower()[:20] or f"user{user.pk}"
        candidate = base
        suffix = 1
        while User.objects.filter(username=candidate).exclude(pk=user.pk).exists():
            text = str(suffix)
            candidate = f"{base[: max(1, 30 - len(text))]}{text}"
            suffix += 1
        user.username = candidate
        user.save(update_fields=["username"])


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="username",
            field=models.CharField(
                max_length=30,
                null=True,
                blank=True,
                validators=[UnicodeUsernameValidator()],
            ),
        ),
        migrations.RunPython(backfill_usernames, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="username",
            field=models.CharField(
                max_length=30,
                unique=True,
                validators=[UnicodeUsernameValidator()],
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="email",
            field=models.EmailField(max_length=254, null=True, blank=True, unique=True),
        ),
    ]
