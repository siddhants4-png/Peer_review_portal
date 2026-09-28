from django import forms

from .models import Review


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["recommendation", "confidence", "overall_score", "comments_to_authors", "comments_to_chair"]
        widgets = {
            "recommendation": forms.Select(attrs={"class": "form-select"}),
            "confidence": forms.Select(attrs={"class": "form-select"}),
            "overall_score": forms.Select(attrs={"class": "form-select"}),
            "comments_to_authors": forms.Textarea(attrs={"class": "form-control", "rows": 8}),
            "comments_to_chair": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }
        help_texts = {
            "comments_to_chair": "Confidential - only the Chair/Co-Chairs will see this, never the authors.",
        }
