from django.db import migrations, models
import django.db.models.deletion
import uuid


class Migration(migrations.Migration):

    dependencies = [
        ("bills", "0002_billitem_locked_at_billitem_locked_by_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="ReceiptJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("QUEUED", "Queued"), ("PROCESSING", "Processing"), ("COMPLETED", "Completed"), ("FAILED", "Failed")], default="QUEUED", max_length=20)),
                ("source_file_name", models.CharField(max_length=255)),
                ("image_path", models.CharField(max_length=500)),
                ("error_message", models.TextField(blank=True, default="")),
                ("progress_current", models.PositiveIntegerField(default=0)),
                ("progress_total", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="receipt_jobs", to="bills.session")),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
    ]