from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from papers.models import Paper, PaperVersion
from venues.models import Venue, VenueRole

from .models import Review, ReviewAssignment


class ReviewBacklogTests(TestCase):
    """A reviewer must finish reviewing the oldest outstanding manuscript
    version before the form will offer them a newer one - if the author
    jumps from v2 to v3 while the reviewer hasn't submitted on v2 yet, the
    reviewer still only ever sees v2 until they submit it.
    """

    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.reviewer = User.objects.create_user(email="rev@test.com", password="pw12345!rev")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")

        self.venue = Venue.objects.create(name="Test Venue", acronym="TV", year=2026)
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="v1.pdf",
        )
        self.v1 = PaperVersion.objects.create(paper=self.paper, number=1, manuscript="v1.pdf", submitted_by=self.author)
        self.v2 = PaperVersion.objects.create(paper=self.paper, number=2, manuscript="v2.pdf", submitted_by=self.author)
        self.v3 = PaperVersion.objects.create(paper=self.paper, number=3, manuscript="v3.pdf", submitted_by=self.author)

        self.assignment = ReviewAssignment.objects.create(paper=self.paper, reviewer=self.reviewer, assigned_by=self.chair)
        self.client.force_login(self.reviewer)

    def _submit(self):
        return self.client.post(reverse("reviews:review_form", args=[self.assignment.id]), {
            "recommendation": Review.Recommendation.WEAK_ACCEPT, "confidence": 3,
            "comments_to_authors": "ok", "submit_final": "1",
        })

    def test_form_targets_oldest_unreviewed_version_not_latest(self):
        resp = self.client.get(reverse("reviews:review_form", args=[self.assignment.id]))
        self.assertEqual(resp.context["version"].number, 1)
        self.assertTrue(resp.context["is_behind"])

    def test_submitting_v1_advances_to_v2_not_v3(self):
        self._submit()
        resp = self.client.get(reverse("reviews:review_form", args=[self.assignment.id]))
        self.assertEqual(resp.context["version"].number, 2)
        self.assertTrue(resp.context["is_behind"])

    def test_catching_up_reaches_latest_version(self):
        self._submit()  # v1
        self._submit()  # v2
        resp = self.client.get(reverse("reviews:review_form", args=[self.assignment.id]))
        self.assertEqual(resp.context["version"].number, 3)
        self.assertFalse(resp.context["is_behind"])

    def test_earlier_submitted_review_shown_as_past_review(self):
        self._submit()  # v1
        resp = self.client.get(reverse("reviews:review_form", args=[self.assignment.id]))
        past_numbers = [r.version.number for r in resp.context["past_reviews"]]
        self.assertEqual(past_numbers, [1])

    def test_both_versions_visible_to_author_immediately_no_gating(self):
        self._submit()  # v1
        self._submit()  # v2
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        numbers = sorted(row["version"].number for row in resp.context["reviews"])
        self.assertEqual(numbers, [1, 2])
