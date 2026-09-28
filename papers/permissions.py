from venues.models import Venue, VenueRole
from venues.permissions import get_roles, is_chair_or_cochair


def _show_real_names(paper, access):
    """Reviewer identity is anonymized to non-managers only under Single or
    Double blind review. Under Open review (no blinding), everyone sees
    everyone's real name - who submitted, and who reviewed/commented.
    """
    return access["manages"] or paper.venue.blind_mode == Venue.BlindMode.OPEN


def reviewer_label_map(paper):
    """{reviewer_user_id: "Reviewer N"}, numbered by assignment order.

    Built from `ReviewAssignment` (not `Review`) so a reviewer who hasn't
    submitted a formal review yet still gets a stable label the moment
    they're assigned - e.g. to label their comments in the discussion thread.
    """
    reviewer_ids = list(
        paper.assignments.order_by("id").values_list("reviewer_id", flat=True)
    )
    return {reviewer_id: f"Reviewer {i + 1}" for i, reviewer_id in enumerate(reviewer_ids)}


def visible_reviews(paper, access):
    """Every submitted review across all manuscript versions, newest version
    first - visible immediately on submission, no release step. Chairs/
    co-chairs get the reviewer's real name and their confidential
    `comments_to_chair`; everyone else (author, other reviewers) gets the
    anonymous "Reviewer N" label and never sees `comments_to_chair` (the
    template gates that field on `manages`).
    """
    from reviews.models import Review

    labels = reviewer_label_map(paper)
    show_real_names = _show_real_names(paper, access)
    reviews = (
        Review.objects.filter(assignment__paper=paper, submitted_at__isnull=False)
        .select_related("assignment__reviewer", "version")
        .order_by("-version__number", "assignment_id")
    )
    return [
        {
            "label": r.assignment.reviewer.display_name() if show_real_names else labels.get(r.assignment.reviewer_id, "Reviewer"),
            "review": r,
            "version": r.version,
        }
        for r in reviews
    ]


def average_score(paper):
    """(average overall_score rounded to 1 decimal, count) across the
    *latest version's* submitted reviews that have a score - or (None, 0)
    if none do. Scoped to the current version so it reflects the current
    round rather than a stale mix of old-version scores.
    """
    from reviews.models import Review

    latest_version = paper.latest_version
    if latest_version is None:
        return None, 0
    scores = list(
        Review.objects.filter(
            assignment__paper=paper, version=latest_version,
            submitted_at__isnull=False, overall_score__isnull=False,
        ).values_list("overall_score", flat=True)
    )
    if not scores:
        return None, 0
    return round(sum(scores) / len(scores), 1), len(scores)


def can_comment(access):
    """Whether this viewer (given their `paper_access` dict) may post to the
    paper's discussion thread: authors, assigned reviewers, and chairs/co-chairs.
    """
    return bool(access["is_author"] or access["is_assigned_reviewer"] or access["manages"])


def visible_comments(user, paper, access):
    """Discussion-thread comments this viewer is allowed to see, each paired
    with the name/label to display for its poster.

    Chairs/co-chairs see everything under real names. Confidential comments
    (a reviewer's private note to the chair) are hidden from everyone else.
    Reviewer-authored, non-confidential comments are visible to the author
    immediately (same as reviews - no release step), anonymized under
    Single/Double blind and under the reviewer's real name under Open
    review. Author-authored comments are shown as "Author" to reviewer-only
    viewers on double-blind venues.
    """
    labels = reviewer_label_map(paper)
    is_reviewer_only = access["is_assigned_reviewer"] and not access["manages"]
    show_real_names = _show_real_names(paper, access)

    rows = []
    for comment in paper.comments.select_related("author").all():
        poster_id = comment.author_id
        is_reviewer_post = poster_id in labels

        if comment.is_confidential and not access["manages"] and poster_id != user.id:
            continue

        if show_real_names:
            poster_label = comment.author.display_name() if comment.author else "(removed user)"
        elif is_reviewer_post and poster_id != user.id:
            poster_label = labels[poster_id]
        elif is_reviewer_only and paper.venue.is_double_blind and not is_reviewer_post and poster_id != user.id:
            poster_label = "Author"
        else:
            poster_label = comment.author.display_name() if comment.author else "(removed user)"

        rows.append({"comment": comment, "poster_label": poster_label})
    return rows


def resolve_manuscript(manuscript, anonymized_manuscript, venue, roles):
    """Blind-review file resolution shared by `Paper.manuscript_for` and the
    per-version download links: a reviewer-only viewer on a double-blind
    venue always gets the anonymized file, never the identified one.
    """
    is_reviewer_only = bool(roles & {VenueRole.Role.REVIEWER}) and not bool(
        roles & {VenueRole.Role.CHAIR, VenueRole.Role.CO_CHAIR}
    )
    if venue.is_double_blind and is_reviewer_only:
        return anonymized_manuscript or manuscript
    return manuscript


def paper_access(user, paper):
    """Return the viewer's relationship to a paper: which roles they hold on
    the venue, whether they manage it, are an assigned reviewer, or an author.

    Any Reviewer on the venue can view a paper's details (respecting the
    blind-review mode) even before being assigned - they need to see the
    title/abstract/manuscript in order to bid on it.
    """
    venue = paper.venue
    roles = get_roles(user, venue)
    manages = is_chair_or_cochair(user, venue)

    is_venue_reviewer = VenueRole.Role.REVIEWER in roles
    is_assigned_reviewer = paper.assignments.filter(reviewer=user).exists()
    is_author = paper.submitted_by_id == user.id or paper.authors.filter(user=user).exists()

    can_view = manages or is_venue_reviewer or is_author
    return {
        "roles": roles,
        "manages": manages,
        "is_venue_reviewer": is_venue_reviewer,
        "is_assigned_reviewer": is_assigned_reviewer,
        "is_author": is_author,
        "can_view": can_view,
    }
