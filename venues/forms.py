from django import forms

from .models import Track, Venue, VenueRole

DATETIME_WIDGET = forms.DateTimeInput(attrs={"type": "datetime-local", "class": "form-control"})


class VenueForm(forms.ModelForm):
    chair_email = forms.EmailField(
        label="Chair's email",
        help_text="If this person doesn't have an account yet, we'll email them an invite to set a password.",
    )

    class Meta:
        model = Venue
        fields = [
            "name", "acronym", "venue_type", "year", "description", "blind_mode",
            "co_chairs_manage_decisions", "format_template", "format_page_limit", "format_check_enforced",
            "submission_deadline", "review_deadline", "rebuttal_deadline",
            "decision_date", "camera_ready_deadline",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "acronym": forms.TextInput(attrs={"class": "form-control"}),
            "venue_type": forms.Select(attrs={"class": "form-select"}),
            "year": forms.NumberInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "blind_mode": forms.Select(attrs={"class": "form-select"}),
            "format_template": forms.Select(attrs={"class": "form-select"}),
            "format_page_limit": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Use template default"}),
            "submission_deadline": DATETIME_WIDGET,
            "review_deadline": DATETIME_WIDGET,
            "rebuttal_deadline": DATETIME_WIDGET,
            "decision_date": DATETIME_WIDGET,
            "camera_ready_deadline": DATETIME_WIDGET,
        }


class VenueSettingsForm(forms.ModelForm):
    class Meta:
        model = Venue
        fields = [
            "name", "description", "blind_mode", "co_chairs_manage_decisions", "status",
            "format_template", "format_page_limit", "format_check_enforced",
            "submission_deadline", "review_deadline", "rebuttal_deadline",
            "decision_date", "camera_ready_deadline",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "blind_mode": forms.Select(attrs={"class": "form-select"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "format_template": forms.Select(attrs={"class": "form-select"}),
            "format_page_limit": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Use template default"}),
            "submission_deadline": DATETIME_WIDGET,
            "review_deadline": DATETIME_WIDGET,
            "rebuttal_deadline": DATETIME_WIDGET,
            "decision_date": DATETIME_WIDGET,
            "camera_ready_deadline": DATETIME_WIDGET,
        }


class InviteRoleForm(forms.Form):
    email = forms.EmailField(
        label="Email address", widget=forms.EmailInput(attrs={"class": "form-control"})
    )
    role = forms.ChoiceField(widget=forms.Select(attrs={"class": "form-select"}))

    def __init__(self, *args, allowed_roles=None, **kwargs):
        super().__init__(*args, **kwargs)
        allowed_roles = allowed_roles or [VenueRole.Role.REVIEWER, VenueRole.Role.AUTHOR]
        self.fields["role"].choices = [(r, VenueRole.Role(r).label) for r in allowed_roles]


class TrackForm(forms.ModelForm):
    class Meta:
        model = Track
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }
