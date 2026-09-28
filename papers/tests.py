from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from reviews.models import Review, ReviewAssignment
from venues.models import Venue, VenueRole

from .models import Paper, PaperVersion


def _pdf(name="paper.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 fake", content_type="application/pdf")


class PaperVersionTests(TestCase):
    """A paper's manuscript history: the initial submission is version 1,
    authors may push further versions while the paper is open, and reviewer
    downloads of any version still respect double-blind anonymization.
    """

    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.reviewer = User.objects.create_user(email="rev@test.com", password="pw12345!rev")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, blind_mode=Venue.BlindMode.DOUBLE,
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="v1.pdf", anonymized_manuscript="v1_anon.pdf",
        )
        PaperVersion.objects.create(
            paper=self.paper, number=1, manuscript="v1.pdf", anonymized_manuscript="v1_anon.pdf",
            change_note="Initial submission", submitted_by=self.author,
        )
        self.assignment = ReviewAssignment.objects.create(
            paper=self.paper, reviewer=self.reviewer, assigned_by=self.chair
        )

    def _submit_revision(self, note="Addressed reviewer feedback."):
        self.client.force_login(self.author)
        return self.client.post(reverse("papers:new_version", args=[self.paper.id]), {
            "manuscript": _pdf("v2.pdf"),
            "anonymized_manuscript": _pdf("v2_anon.pdf"),
            "change_note": note,
        })

    def test_author_can_submit_a_new_version(self):
        resp = self._submit_revision()
        self.assertEqual(resp.status_code, 302)
        self.paper.refresh_from_db()
        self.assertEqual(self.paper.versions.count(), 2)
        self.assertEqual(self.paper.latest_version.number, 2)
        self.assertIn("v2", self.paper.manuscript.name)

    def test_non_author_cannot_submit_a_new_version(self):
        self.client.force_login(self.reviewer)
        resp = self.client.post(reverse("papers:new_version", args=[self.paper.id]), {
            "manuscript": _pdf("v2.pdf"), "anonymized_manuscript": _pdf("v2_anon.pdf"),
        })
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.paper.versions.count(), 1)

    def test_reviewer_sees_anonymized_file_for_every_version(self):
        self._submit_revision()
        self.client.force_login(self.reviewer)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        for row in resp.context["version_rows"]:
            self.assertIn("anon", row["manuscript"].name)

    def test_chair_sees_identified_file_for_every_version(self):
        self._submit_revision()
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        v2_row = next(r for r in resp.context["version_rows"] if r["version"].number == 2)
        self.assertNotIn("anon", v2_row["manuscript"].name)


class AverageScoreTests(TestCase):
    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.rev1 = User.objects.create_user(email="rev1@test.com", password="pw12345!rev1")
        self.rev2 = User.objects.create_user(email="rev2@test.com", password="pw12345!rev2")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")

        self.venue = Venue.objects.create(name="Test Venue", acronym="TV", year=2026)
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="Scored Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="v1.pdf",
        )
        self.version = PaperVersion.objects.create(
            paper=self.paper, number=1, manuscript="v1.pdf", submitted_by=self.author,
        )
        for reviewer, score in [(self.rev1, 4), (self.rev2, 2)]:
            assignment = ReviewAssignment.objects.create(paper=self.paper, reviewer=reviewer, assigned_by=self.chair)
            Review.objects.create(
                assignment=assignment, version=self.version,
                recommendation=Review.Recommendation.WEAK_ACCEPT, confidence=3,
                overall_score=score, comments_to_authors="ok", submitted_at=timezone.now(),
            )

    def test_average_score_shown_on_paper_list(self):
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:venue_list", args=[self.venue.slug]))
        self.assertContains(resp, "3.0 / 5 (2)")

    def test_average_score_shown_on_paper_detail(self):
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "3.0 / 5 (2)")

    def test_draft_review_without_score_excluded_from_average(self):
        ReviewAssignment.objects.filter(paper=self.paper).first()
        third = User.objects.create_user(email="rev3@test.com", password="pw12345!rev3")
        assignment = ReviewAssignment.objects.create(paper=self.paper, reviewer=third, assigned_by=self.chair)
        Review.objects.create(
            assignment=assignment, version=self.version,
            recommendation=Review.Recommendation.BORDERLINE, confidence=2,
            comments_to_authors="no score given", submitted_at=timezone.now(),
        )
        from .permissions import average_score
        avg, count = average_score(self.paper)
        self.assertEqual(count, 2)
        self.assertEqual(avg, 3.0)


class OpenReviewTransparencyTests(TestCase):
    """Under Open review (no blinding), nobody is anonymized: the author
    sees the reviewer's real name on both the review and the discussion
    thread, not "Reviewer N". Single/Double blind venues keep anonymizing
    (covered by RebuttalTests/PaperCommentTests using the DOUBLE default).
    """

    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.reviewer = User.objects.create_user(email="rev@test.com", password="pw12345!rev")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, blind_mode=Venue.BlindMode.OPEN,
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="Open Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="v1.pdf",
        )
        self.version = PaperVersion.objects.create(
            paper=self.paper, number=1, manuscript="v1.pdf", submitted_by=self.author,
        )
        self.assignment = ReviewAssignment.objects.create(paper=self.paper, reviewer=self.reviewer, assigned_by=self.chair)
        Review.objects.create(
            assignment=self.assignment, version=self.version,
            recommendation=Review.Recommendation.REJECT, confidence=3,
            comments_to_authors="Not convinced.", submitted_at=timezone.now(),
        )

    def test_author_sees_reviewer_real_name_on_review(self):
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "rev@test.com")
        self.assertNotContains(resp, "Reviewer 1")

    def test_author_sees_reviewer_real_name_on_comment(self):
        self.client.force_login(self.reviewer)
        self.client.post(reverse("discussions:add_comment", args=[self.paper.id]), {"body": "A note."})
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "rev@test.com")
        self.assertNotContains(resp, "Reviewer 1")
