def pending_version_for(assignment):
    """The manuscript version this assignment's reviewer should review next.

    Always the *oldest* version they haven't submitted a review for yet -
    this is the backlog rule: a reviewer can't jump ahead to a newer version
    while an earlier one is still outstanding. If they're fully caught up
    (every version so far has a submitted review), returns the latest
    version, so they can still view/edit their most recent review.
    """
    versions = list(assignment.paper.versions.order_by("number"))
    if not versions:
        return None
    reviewed_version_ids = set(
        assignment.reviews.filter(submitted_at__isnull=False).values_list("version_id", flat=True)
    )
    for version in versions:
        if version.id not in reviewed_version_ids:
            return version
    return versions[-1]
