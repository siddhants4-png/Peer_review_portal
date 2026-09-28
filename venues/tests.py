import shutil
import tempfile
import zipfile
from io import BytesIO

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from papers.models import Paper

from .models import Venue, VenueRole


class VenueCreateTests(TestCase):
    """Any signed-in user can start a new venue, and becomes its Chair."""

    def setUp(self):
        self.user = User.objects.create_user(email="newchair@test.com", password="pw12345!newchair")

    def test_any_logged_in_user_can_create_a_venue(self):
        self.client.force_login(self.user)
        resp = self.client.post(reverse("venues:create"), {
            "name": "My Conference", "acronym": "MC", "venue_type": Venue.VenueType.CONFERENCE,
            "year": 2027, "description": "", "blind_mode": Venue.BlindMode.OPEN,
            "chair_email": "newchair@test.com",
        })
        self.assertEqual(resp.status_code, 302)
        venue = Venue.objects.get(acronym="MC")
        self.assertTrue(
            VenueRole.objects.filter(venue=venue, user=self.user, role=VenueRole.Role.CHAIR).exists()
        )

    def test_creator_becomes_chair_by_default_without_typing_own_email(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("venues:create"))
        self.assertContains(resp, "newchair@test.com")

    def test_chair_emailed_when_venue_created(self):
        self.client.force_login(self.user)
        self.client.post(reverse("venues:create"), {
            "name": "My Conference", "acronym": "MC", "venue_type": Venue.VenueType.CONFERENCE,
            "year": 2027, "description": "", "blind_mode": Venue.BlindMode.OPEN,
            "chair_email": "newchair@test.com",
        })
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["newchair@test.com"])
        self.assertIn("Chair", mail.outbox[0].subject)

    def test_logged_out_user_cannot_create_a_venue(self):
        resp = self.client.get(reverse("venues:create"))
        self.assertEqual(resp.status_code, 302)  # redirected to login


class VenueWindowPropertyTests(TestCase):
    """submission_open and rebuttal_open are date-driven, not manual toggles."""

    def setUp(self):
        self.venue = Venue.objects.create(name="Test Venue", acronym="TV", year=2026)

    def test_submission_open_by_default(self):
        self.assertTrue(self.venue.submission_open)

    def test_submission_closed_before_start_date(self):
        self.venue.submission_start_date = timezone.now() + timezone.timedelta(days=1)
        self.assertFalse(self.venue.submission_open)

    def test_submission_closed_after_deadline(self):
        self.venue.submission_deadline = timezone.now() - timezone.timedelta(days=1)
        self.assertFalse(self.venue.submission_open)

    def test_submission_closed_once_venue_closed(self):
        self.venue.status = Venue.Status.CLOSED
        self.assertFalse(self.venue.submission_open)

    def test_rebuttal_open_by_default(self):
        self.assertTrue(self.venue.rebuttal_open)

    def test_rebuttal_closed_after_deadline(self):
        self.venue.rebuttal_deadline = timezone.now() - timezone.timedelta(days=1)
        self.assertFalse(self.venue.rebuttal_open)


class CloseoutArchiveTests(TestCase):
    """Closing a venue zips every paper's latest manuscript + camera-ready
    file and emails it only to the literal Chair role - never Co-Chairs.
    """

    def setUp(self):
        self._media_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self._media_dir, ignore_errors=True)
        self._media_override = override_settings(MEDIA_ROOT=self._media_dir)
        self._media_override.enable()
        self.addCleanup(self._media_override.disable)

        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.cochair = User.objects.create_user(email="cochair@test.com", password="pw12345!cochair")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, status=Venue.Status.CAMERA_READY,
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.cochair, role=VenueRole.Role.CO_CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k", submitted_by=self.author,
            manuscript=SimpleUploadedFile("m.pdf", b"%PDF-1.4 manuscript"),
            camera_ready_manuscript=SimpleUploadedFile("cr.pdf", b"%PDF-1.4 camera-ready"),
        )

    def _close_venue(self):
        self.client.force_login(self.chair)
        return self.client.post(reverse("venues:settings", args=[self.venue.slug]), {
            "name": self.venue.name, "description": "", "blind_mode": self.venue.blind_mode,
            "status": Venue.Status.CLOSED,
        })

    def test_closeout_email_sent_only_to_chair(self):
        resp = self._close_venue()
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["chair@test.com"])

    def test_closeout_zip_contains_manuscript_and_camera_ready(self):
        self._close_venue()
        attachment_name, content, mimetype = mail.outbox[0].attachments[0]
        self.assertEqual(mimetype, "application/zip")
        with zipfile.ZipFile(BytesIO(content)) as zf:
            names = zf.namelist()
        self.assertTrue(any("latest" in n for n in names))
        self.assertTrue(any("camera_ready" in n for n in names))
