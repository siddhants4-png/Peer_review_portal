import django.db.models.deletion
from django.db import migrations, models


def backfill_review_version(apps, schema_editor):
    """Every Review created before per-version reviews existed only ever
    applied to a paper's first submission - point it at version 1.
    """
    Review = apps.get_model("reviews", "Review")
    PaperVersion = apps.get_model("papers", "PaperVersion")
    for review in Review.objects.select_related("assignment").all():
        version = (
            PaperVersion.objects.filter(paper_id=review.assignment.paper_id)
            .order_by("number").first()
        )
        if version:
            review.version_id = version.id
            review.save(update_fields=["version_id"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("reviews", "0002_review_overall_score"),
        ("papers", "0003_paperversion"),
    ]

    operations = [
        migrations.AddField(
            model_name="review",
            name="version",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.CASCADE, related_name="reviews",
                to="papers.paperversion", help_text="The manuscript version this review evaluates.",
            ),
        ),
        migrations.RunPython(backfill_review_version, noop),
        migrations.AlterField(
            model_name="review",
            name="version",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="reviews",
                to="papers.paperversion", help_text="The manuscript version this review evaluates.",
            ),
        ),
        migrations.AlterField(
            model_name="review",
            name="assignment",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="reviews", to="reviews.reviewassignment"
            ),
        ),
        migrations.AlterModelOptions(
            name="review",
            options={"ordering": ["version__number"]},
        ),
        migrations.AddConstraint(
            model_name="review",
            constraint=models.UniqueConstraint(
                fields=("assignment", "version"), name="unique_review_per_assignment_version"
            ),
        ),
    ]
