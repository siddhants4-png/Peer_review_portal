from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from papers.models import Paper
from reviews.models import ReviewAssignment
from venues.models import Venue, VenueRole

from .models import PaperComment


class PaperCommentTests(TestCase):
    """The discussion thread: authors, assigned reviewers, and chairs can
    post; reviewer-authored comments stay hidden from authors until the
    review-release gate opens (same timing as formal reviews) and reviewer
    identity is always anonymized to the author; confidential comments never
    reach the author or other reviewers.
    """

    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.reviewer = User.objects.create_user(email="rev@test.com", password="pw12345!rev")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")
        self.outsider = User.objects.create_user(email="outsider@test.com", password="pw12345!outsider")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, status=Venue.Status.REVIEWING,
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="v1.pdf",
        )
        ReviewAssignment.objects.create(paper=self.paper, reviewer=self.reviewer, assigned_by=self.chair)

    def _post(self, user, **fields):
        self.client.force_login(user)
        data = {"body": "A comment", "is_confidential": "", **fields}
        data = {k: v for k, v in data.items() if v != ""}
        return self.client.post(reverse("discussions:add_comment", args=[self.paper.id]), data)

    def test_author_can_post_a_comment(self):
        resp = self._post(self.author, body="Please see the revised section 3.")
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(PaperComment.objects.filter(paper=self.paper).count(), 1)

    def test_outsider_cannot_post_a_comment(self):
        resp = self._post(self.outsider)
        self.assertEqual(resp.status_code, 403)

    def test_reviewer_comment_hidden_from_author_before_rebuttal_phase(self):
        self._post(self.reviewer, body="Needs more baselines.")
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "Needs more baselines.")

    def test_reviewer_comment_visible_to_author_after_rebuttal_phase_and_anonymized(self):
        self._post(self.reviewer, body="Needs more baselines.")
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "Needs more baselines.")
        self.assertContains(resp, "Reviewer 1")
        self.assertNotContains(resp, "rev@test.com")

    def test_confidential_comment_hidden_from_author_even_after_rebuttal_opens(self):
        self._post(self.reviewer, body="Private flag for the chair.", is_confidential="on")
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "Private flag for the chair.")

    def test_confidential_comment_visible_to_chair(self):
        self._post(self.reviewer, body="Private flag for the chair.", is_confidential="on")
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "Private flag for the chair.")

    def test_author_cannot_force_a_comment_confidential(self):
        self._post(self.author, body="Author note.", is_confidential="on")
        comment = PaperComment.objects.get(paper=self.paper)
        self.assertFalse(comment.is_confidential)

    def test_chair_always_sees_real_names(self):
        self._post(self.reviewer, body="Needs more baselines.")
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "rev@test.com")
