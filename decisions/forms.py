from django import forms

from .models import Decision


class DecisionForm(forms.ModelForm):
    class Meta:
        model = Decision
        fields = ["outcome", "summary_for_authors"]
        widgets = {
            "outcome": forms.Select(attrs={"class": "form-select"}),
            "summary_for_authors": forms.Textarea(attrs={"class": "form-control", "rows": 5}),
        }
        help_texts = {
            "summary_for_authors": "Meta-review shown to authors once you release the decision.",
        }
