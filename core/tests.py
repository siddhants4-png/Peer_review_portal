"""Integration tests for the cross-app permission matrix.

This is the highest-risk area of the app: a wrong role check here means a
Co-Chair could do something only the Chair should, or a reviewer/author
could see something a double-blind venue is supposed to hide from them.
"""

from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from decisions.models import Decision
from papers.format_check import FormatCheckResult
from papers.models import Paper, PaperAuthor
from reviews.models import Bid, ConflictOfInterest, Review, ReviewAssignment
from venues.models import FormatTemplate, Venue, VenueRole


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

    def test_chair_can_appoint_another_chair(self):
        self.client.force_login(self.chair)
        resp = self.client.post(
            reverse("venues:roles", args=[self.venue.slug]),
            {"email": "newchair@test.com", "role": VenueRole.Role.CHAIR},
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(
            VenueRole.objects.filter(
                venue=self.venue, user__email="newchair@test.com", role=VenueRole.Role.CHAIR
            ).exists()
        )

    def test_cochair_cannot_appoint_chair(self):
        self.client.force_login(self.cochair)
        resp = self.client.post(
            reverse("venues:roles", args=[self.venue.slug]),
            {"email": "sneaky@test.com", "role": VenueRole.Role.CHAIR},
        )
        self.assertFalse(
            VenueRole.objects.filter(venue=self.venue, user__email="sneaky@test.com").exists()
        )

    def test_last_chair_cannot_be_removed(self):
        chair_role = VenueRole.objects.get(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        self.client.force_login(self.chair)
        resp = self.client.post(reverse("venues:role_remove", args=[self.venue.slug, chair_role.id]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(VenueRole.objects.filter(pk=chair_role.pk).exists())

    def test_second_chair_can_be_removed_by_chair(self):
        second_chair = User.objects.create_user(email="second@test.com", password="pw12345!second")
        role = VenueRole.objects.create(venue=self.venue, user=second_chair, role=VenueRole.Role.CHAIR)
        self.client.force_login(self.chair)
        resp = self.client.post(reverse("venues:role_remove", args=[self.venue.slug, role.id]))
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(VenueRole.objects.filter(pk=role.pk).exists())

    def test_cochair_cannot_remove_a_chair(self):
        second_chair = User.objects.create_user(email="second@test.com", password="pw12345!second")
        role = VenueRole.objects.create(venue=self.venue, user=second_chair, role=VenueRole.Role.CHAIR)
        self.client.force_login(self.cochair)
        resp = self.client.post(reverse("venues:role_remove", args=[self.venue.slug, role.id]))
        self.assertEqual(resp.status_code, 403)
        self.assertTrue(VenueRole.objects.filter(pk=role.pk).exists())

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
        Decision.objects.create(
            paper=self.paper, outcome=Decision.Outcome.ACCEPT, decided_by=self.chair,
            released_at=timezone.now(),
        )
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertIsNotNone(resp.context["decision"])


class RebuttalTests(TestCase):
    """Reviews only open up to authors once the venue enters the rebuttal
    phase, reviewer identity and comments_to_chair stay hidden, and only the
    paper's own author can write/submit its rebuttal, and only while open.
    """

    def setUp(self):
        self.chair = User.objects.create_user(email="chair@test.com", password="pw12345!chair")
        self.reviewer = User.objects.create_user(email="rev@test.com", password="pw12345!rev")
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")
        self.other_author = User.objects.create_user(email="other@test.com", password="pw12345!other")

        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, status=Venue.Status.REVIEWING,
        )
        VenueRole.objects.create(venue=self.venue, user=self.chair, role=VenueRole.Role.CHAIR)
        VenueRole.objects.create(venue=self.venue, user=self.reviewer, role=VenueRole.Role.REVIEWER)
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

        self.paper = Paper.objects.create(
            venue=self.venue, title="A Paper", abstract="abs", keywords="k",
            submitted_by=self.author, manuscript="fake.pdf",
        )
        assignment = ReviewAssignment.objects.create(paper=self.paper, reviewer=self.reviewer, assigned_by=self.chair)
        Review.objects.create(
            assignment=assignment, recommendation=Review.Recommendation.WEAK_ACCEPT, confidence=3,
            comments_to_authors="Please clarify section 3.",
            comments_to_chair="I'm on the fence, deferring to the other reviewers.",
            submitted_at=timezone.now(),
        )

    def test_reviews_hidden_from_author_before_rebuttal_phase(self):
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "Please clarify section 3.")

    def test_reviews_visible_to_author_during_rebuttal_phase(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertContains(resp, "Please clarify section 3.")
        self.assertContains(resp, "Reviewer 1")

    def test_comments_to_chair_never_shown_to_author(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "I'm on the fence")

    def test_reviewer_identity_not_leaked_to_author(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.get(reverse("papers:detail", args=[self.paper.id]))
        self.assertNotContains(resp, "rev@test.com")

    def test_rebuttal_edit_blocked_outside_rebuttal_phase(self):
        self.client.force_login(self.author)
        resp = self.client.post(reverse("rebuttals:edit", args=[self.paper.id]), {
            "content": "Thanks for the feedback.", "submit_final": "1",
        })
        self.assertEqual(resp.status_code, 403)

    def test_non_author_cannot_access_rebuttal(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.other_author)
        resp = self.client.get(reverse("rebuttals:edit", args=[self.paper.id]))
        self.assertEqual(resp.status_code, 403)

    def test_author_can_submit_rebuttal_during_open_phase(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        resp = self.client.post(reverse("rebuttals:edit", args=[self.paper.id]), {
            "content": "Thanks for the feedback.", "submit_final": "1",
        })
        self.assertEqual(resp.status_code, 302)
        self.paper.refresh_from_db()
        self.assertTrue(self.paper.rebuttal.is_submitted)
        self.assertEqual(self.paper.rebuttal.content, "Thanks for the feedback.")

    def test_chair_sees_rebuttal_on_decision_page(self):
        self.venue.status = Venue.Status.REBUTTAL
        self.venue.save(update_fields=["status"])
        self.client.force_login(self.author)
        self.client.post(reverse("rebuttals:edit", args=[self.paper.id]), {
            "content": "Thanks for the feedback.", "submit_final": "1",
        })
        self.client.force_login(self.chair)
        resp = self.client.get(reverse("decisions:paper_decision", args=[self.paper.id]))
        self.assertContains(resp, "Thanks for the feedback.")


class FormatComplianceTests(TestCase):
    """The venue's format-check gate blocks non-compliant submissions when
    enforced, and only warns (still saving the paper) when it isn't.
    """

    def setUp(self):
        self.author = User.objects.create_user(email="author@test.com", password="pw12345!author")
        self.template = FormatTemplate.objects.create(
            name="Strict Format", page_size="letter", columns=2,
            font_keywords="times", min_font_size_pt="10.0", page_limit=6,
        )
        self.venue = Venue.objects.create(
            name="Test Venue", acronym="TV", year=2026, status=Venue.Status.SUBMISSION_OPEN,
            format_template=self.template, blind_mode=Venue.BlindMode.OPEN,
        )
        VenueRole.objects.create(venue=self.venue, user=self.author, role=VenueRole.Role.AUTHOR)

    def _submit(self):
        pdf = SimpleUploadedFile("paper.pdf", b"%PDF-1.4 fake", content_type="application/pdf")
        data = {
            "title": "A Paper", "abstract": "abs", "keywords": "k", "manuscript": pdf,
            "format_declaration": "on",
            "authors-TOTAL_FORMS": "1", "authors-INITIAL_FORMS": "0",
            "authors-MIN_NUM_FORMS": "1", "authors-MAX_NUM_FORMS": "1000",
            "authors-0-name": "Test Author", "authors-0-email": "author@test.com",
            "authors-0-affiliation": "", "authors-0-order": "0", "authors-0-is_corresponding": "on",
        }
        return self.client.post(reverse("papers:submit", args=[self.venue.slug]), data)

    def test_submission_blocked_when_format_check_fails_and_enforced(self):
        self.client.force_login(self.author)
        with patch("papers.forms.check_manuscript") as mock_check:
            mock_check.return_value = FormatCheckResult(
                passed=False, page_count=9, issues=["Page limit: manuscript is 9 pages, exceeding the 6-page limit."]
            )
            resp = self._submit()
        self.assertEqual(resp.status_code, 200)  # re-rendered form, not redirected
        self.assertContains(resp, "Page limit")
        self.assertFalse(Paper.objects.filter(venue=self.venue).exists())

    def test_submission_allowed_when_format_check_passes(self):
        self.client.force_login(self.author)
        with patch("papers.forms.check_manuscript") as mock_check:
            mock_check.return_value = FormatCheckResult(passed=True, page_count=5, issues=[])
            resp = self._submit()
        self.assertEqual(resp.status_code, 302)
        paper = Paper.objects.get(venue=self.venue)
        self.assertTrue(paper.format_compliance.passed)
        self.assertEqual(paper.format_compliance.page_count, 5)

    def test_submission_allowed_with_warning_when_enforcement_off(self):
        self.venue.format_check_enforced = False
        self.venue.save(update_fields=["format_check_enforced"])
        self.client.force_login(self.author)
        with patch("papers.forms.check_manuscript") as mock_check:
            mock_check.return_value = FormatCheckResult(
                passed=False, page_count=9, issues=["Page limit: over the limit."]
            )
            resp = self._submit()
        self.assertEqual(resp.status_code, 302)
        paper = Paper.objects.get(venue=self.venue)
        self.assertFalse(paper.format_compliance.passed)
