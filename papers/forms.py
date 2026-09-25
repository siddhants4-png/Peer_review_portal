from django import forms
from django.forms import inlineformset_factory

from venues.models import Track

from .models import Paper, PaperAuthor


class PaperForm(forms.ModelForm):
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
        self.venue = venue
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
