from django import forms
from django.forms import inlineformset_factory

from venues.models import Track

from .format_check import check_manuscript
from .models import Paper, PaperAuthor, PaperVersion


class FormatCheckedManuscriptMixin:
    """Shared `clean()` logic for any ModelForm with a `manuscript` FileField
    that should be run through the venue's automated format checker.

    Requires the form to accept a `venue` kwarg (set on `__init__`) and to
    expose `format_declaration`/`anonymized_manuscript` fields the same way
    `PaperForm` does, so `PaperRevisionForm` can reuse this without
    duplicating the `check_manuscript()` wiring.
    """

    def _init_format_check_fields(self, venue):
        self.venue = venue
        self._format_result = None
        if venue is not None and venue.format_template_id:
            self.fields["format_declaration"].required = True
        elif "format_declaration" in self.fields:
            self.fields["format_declaration"].widget = forms.HiddenInput()

    def clean(self):
        cleaned = super().clean()
        manuscript = cleaned.get("manuscript")
        if self.venue is not None and self.venue.format_template_id and manuscript:
            self._format_result = check_manuscript(
                manuscript.file, self.venue.format_template, page_limit=self.venue.format_page_limit
            )
            if not self._format_result.passed and self.venue.format_check_enforced:
                self.add_error(
                    "manuscript",
                    forms.ValidationError(
                        [f"Format check failed: {issue}" for issue in self._format_result.issues]
                    ),
                )
        return cleaned


class PaperForm(FormatCheckedManuscriptMixin, forms.ModelForm):
    format_declaration = forms.BooleanField(
        required=False,
        label="I confirm this manuscript otherwise complies with the venue's margin/spacing and "
              "citation-formatting requirements shown above.",
    )

    class Meta:
        model = Paper
        fields = ["title", "abstract", "keywords", "track", "manuscript", "anonymized_manuscript"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "abstract": forms.Textarea(attrs={"class": "form-control", "rows": 6}),
            "keywords": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. machine learning, nlp, security"}),
            "track": forms.Select(attrs={"class": "form-select"}),
            "manuscript": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "anonymized_manuscript": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, venue=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_format_check_fields(venue)
        if venue is not None:
            self.fields["track"].queryset = Track.objects.filter(venue=venue)
            self.fields["track"].required = False
            if venue.is_double_blind:
                self.fields["anonymized_manuscript"].required = True
                self.fields["anonymized_manuscript"].help_text = (
                    "Required: this venue is double-blind. Upload a version of the PDF with author "
                    "names/affiliations removed - this is what reviewers will see."
                )
            else:
                self.fields["anonymized_manuscript"].widget = forms.HiddenInput()
                self.fields["anonymized_manuscript"].required = False


class PaperRevisionForm(FormatCheckedManuscriptMixin, forms.ModelForm):
    class Meta:
        model = PaperVersion
        fields = ["manuscript", "anonymized_manuscript", "change_note"]
        widgets = {
            "manuscript": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "anonymized_manuscript": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "change_note": forms.Textarea(attrs={
                "class": "form-control", "rows": 4,
                "placeholder": "What changed since the previous version? (e.g. addressed Reviewer 2's concern about ...)",
            }),
        }

    def __init__(self, *args, venue=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._init_format_check_fields(venue)
        if venue is not None and venue.is_double_blind:
            self.fields["anonymized_manuscript"].required = True
            self.fields["anonymized_manuscript"].help_text = (
                "Required: this venue is double-blind. Upload a version of the PDF with author "
                "names/affiliations removed - this is what reviewers will see."
            )
        else:
            self.fields["anonymized_manuscript"].widget = forms.HiddenInput()
            self.fields["anonymized_manuscript"].required = False


class PaperCameraReadyForm(forms.ModelForm):
    class Meta:
        model = Paper
        fields = ["camera_ready_manuscript"]
        widgets = {
            "camera_ready_manuscript": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }


PaperAuthorFormSet = inlineformset_factory(
    Paper,
    PaperAuthor,
    fields=["name", "email", "affiliation", "is_corresponding", "order"],
    extra=1,
    min_num=1,
    validate_min=True,
    can_delete=True,
    widgets={
        "name": forms.TextInput(attrs={"class": "form-control form-control-sm"}),
        "email": forms.EmailInput(attrs={"class": "form-control form-control-sm"}),
        "affiliation": forms.TextInput(attrs={"class": "form-control form-control-sm"}),
        "order": forms.NumberInput(attrs={"class": "form-control form-control-sm", "style": "width:70px"}),
    },
)
