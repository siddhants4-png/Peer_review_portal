import io
import logging
import zipfile

from django.conf import settings
from django.core.mail import EmailMessage
from django.utils.text import slugify

from notifications.services import notify

from .models import VenueRole

logger = logging.getLogger(__name__)


def _build_closeout_zip(venue):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for paper in venue.papers.all():
            folder = f"paper-{paper.id}-{slugify(paper.title)[:60]}"
            if paper.manuscript:
                zf.writestr(f"{folder}/latest{_ext(paper.manuscript.name)}", paper.manuscript.read())
            if paper.camera_ready_manuscript:
                zf.writestr(
                    f"{folder}/camera_ready{_ext(paper.camera_ready_manuscript.name)}",
                    paper.camera_ready_manuscript.read(),
                )
    buffer.seek(0)
    return buffer.getvalue()


def _ext(filename):
    dot = filename.rfind(".")
    return filename[dot:] if dot != -1 else ""


def send_closeout_archive(venue):
    """Zip every paper's latest manuscript + camera-ready file and email it
    only to users holding the literal Chair role on this venue (Co-Chairs are
    intentionally excluded). Returns (sent: bool, chair_count: int).
    """
    from accounts.models import User

    chair_ids = VenueRole.objects.filter(venue=venue, role=VenueRole.Role.CHAIR).values_list(
        "user_id", flat=True
    )
    chairs = list(User.objects.filter(id__in=chair_ids).distinct())
    if not chairs:
        return False, 0

    archive_bytes = _build_closeout_zip(venue)
    filename = f"{venue.slug}-closeout.zip"
    paper_count = venue.papers.count()

    sent = False
    for chair in chairs:
        if not chair.email:
            continue
        try:
            email = EmailMessage(
                subject=f"Closeout archive - {venue}",
                body=(
                    f"Attached is the closeout archive for {venue}: the latest submitted manuscript "
                    f"(and camera-ready file, where uploaded) for all {paper_count} paper(s)."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[chair.email],
            )
            email.attach(filename, archive_bytes, "application/zip")
            email.send(fail_silently=False)
            sent = True
        except Exception:
            logger.exception("Failed to send closeout archive to %s", chair.email)
            continue

        notify(
            chair,
            "closeout_archive_sent",
            f"Closeout archive sent - {venue}",
            f"The closeout archive for {venue} ({paper_count} paper(s)) was emailed to you as {filename}.",
            venue=venue,
            send_email=False,
        )

    return sent, len(chairs)
