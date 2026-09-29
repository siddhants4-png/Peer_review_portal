from django.db import migrations


class Migration(migrations.Migration):
    """Drop decisions_decision, left behind when the decisions app was
    removed (chair decision/release step) without a migration of its own.
    Its dangling FK to papers_paper blocks deleting papers/venues.
    """

    dependencies = [
        ("papers", "0003_paperversion"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP TABLE IF EXISTS decisions_decision;",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
