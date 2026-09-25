"""Integration tests for the cross-app permission matrix.

This is the highest-risk area of the app: a wrong role check here means a
Co-Chair could do something only the Chair should, or a reviewer/author
could see something a double-blind venue is supposed to hide from them.
"""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from decisions.models import Decision
from papers.models import Paper, PaperAuthor
from reviews.models import Bid, ConflictOfInterest, ReviewAssignment
from venues.models import Venue, VenueRole


class PermissionMatrixTests(TestCase):
    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.cochair = User.objects.create_user(email="cochair@test.com", password="pw12345!cochair")
        self.reviewer1 = User.objects.create_user(email="rev1@test.com", password="pw12345!rev1")
        self.reviewer2 = User.objects.create_user(email="rev2@test.com", password="pw12345!rev2")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")
        self.other_author = User.objects.create_user(email="other@test.com", password="pw12345!other")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, blind_mode=Venue.BlindMode.DOUBLE
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.cochair, role=VenueRole.Role.CO_CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer1, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer2, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)
        VenueRole.objects.create(venue=self.venue, user=self.other_author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="fake.pdf", anonymized_manuscript="fake_anon.pdf",
        )
        self.other_paper = Paper.objects.create(
            venue=self.venue, title="Another Paper", abstract="abs", keywords="k",
            submitted_by=self.other_author, manuscript="fake2.pdf", anonymized_manuscript="fake2_anon.pdf",
        )
        PaperAuthor.objects.create(
            paper=self.paper, name="Test Author", email="author@test.com", is_corresponding=True
        )

    # --- Role appointment boundaries ---

    def test_reviewer_cannot_appoint_another_reviewer(self):
        self.client.force_login(self.reviewer1)
        resp = self.client.get(reverse("venues:roles", args=[self.venue.slug]))
        self.assertEqual(resp.status_code, 403)

    def test_cochair_cannot_appoint_cochair(self):
        self.client.force_login(self.cochair)
        resp = self.client.post(
            reverse("venues:roles", args=[self.venue.slug]),
            {"email": "sneaky@test.com", "role": VenueRole.Role.CO_CHAIR},
        )
        # The form only offers roles this user is allowed to grant, so a
        # co-chair posting "co_chair" fails validation rather than succeeding.
        self.assertFalse(
            VenueRole.objects.filter(venue=self.venue, user__email="sneaky@test.com").exists()
        )

    def test_chair_can_appoint_cochair(self):
        self.client.force_login(self.chair)
        resp = self.client.post(
            reverse("venues:roles", args=[self.venue.slug]),
            {"email": "newcochair@test.com", "role": VenueRole.Role.CO_CHAIR},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(
            VenueRole.objects.filter(
                venue=self.venue, user__email="newcochair@test.com", role=VenueRole.Role.CO_CHAIR
            ).exists()
        )

    def test_cochair_can_appoint_reviewer(self):
        self.client.force_login(self.cochair)
        resp = self.client.post(
            reverse("venues:roles", args=[self.venue.slug]),
            {"email": "newrev@test.com", "role": VenueRole.Role.REVIEWER},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(
            VenueRole.objects.filter(
                venue=self.venue, user__email="newrev@test.com", role=VenueRole.Role.REVIEWER
            ).exists()
        )

    # --- Author isolation ---

    def test_author_cannot_see_other_authors_paper_list_entry(self):
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:venue_list", args=[self.venue.slug]))
        self.assertContains(resp, self.paper.title)
        self.assertNotContains(resp, self.other_paper.title)

    def test_author_cannot_open_other_authors_paper_detail(self):
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.other_paper.id]))
        self.assertEqual(resp.status_code, 403)

    # --- Double-blind identity hiding ---

    def test_reviewer_does_not_see_author_identity_in_double_blind_venue(self):
        self.client.force_login(self.reviewer1)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "author@test.com")

    def test_chair_does_see_author_identity(self):
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "author@test.com")

    def test_author_cannot_reach_manager_only_decision_page(self):
        self.client.force_login(self.author)
        resp = self.client.get(reverse("decisions:paper_decision", args=[self.paper.id]))
        self.assertEqual(resp.status_code, 403)

    # --- Conflict of interest blocks assignment ---

    def test_reviewer_with_coi_cannot_be_assigned(self):
        ConflictOfInterest.objects.create(paper=self.paper, user=self.reviewer1, reason="collaborator")
        self.client.force_login(self.chair)
        self.client.post(reverse("reviews:assign_toggle", args=[self.paper.id, self.reviewer1.id]))
        self.assertFalse(
            ReviewAssignment.objects.filter(paper=self.paper, reviewer=self.reviewer1).exists()
        )

    def test_reviewer_with_conflict_bid_cannot_be_assigned(self):
        Bid.objects.create(paper=self.paper, reviewer=self.reviewer2, preference=Bid.Preference.CONFLICT)
        self.client.force_login(self.chair)
        self.client.post(reverse("reviews:assign_toggle", args=[self.paper.id, self.reviewer2.id]))
        self.assertFalse(
            ReviewAssignment.objects.filter(paper=self.paper, reviewer=self.reviewer2).exists()
        )

    def test_reviewer_without_coi_can_be_assigned(self):
        self.client.force_login(self.chair)
        self.client.post(reverse("reviews:assign_toggle", args=[self.paper.id, self.reviewer1.id]))
        self.assertTrue(
            ReviewAssignment.objects.filter(paper=self.paper, reviewer=self.reviewer1).exists()
        )

    # --- Decision release gating ---

    def test_decision_hidden_from_author_until_released(self):
        Decision.objects.create(paper=self.paper, outcome=Decision.Outcome.ACCEPT, decided_by=self.chair)
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "Strong accept")
        self.assertIsNone(resp.context["decision"])

    def test_decision_visible_to_author_after_release(self):
        from django.utils import timezone

        Decision.objects.create(
            paper=self.paper, outcome=Decision.Outcome.ACCEPT, decided_by=self.chair,
            released_at=timezone.now(),
        )
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertIsNotNone(resp.context["decision"])
