from django import forms

from .models import PaperComment


class PaperCommentForm(forms.ModelForm):
    class Meta:
        model = PaperComment
        fields = ["body", "attachment", "is_confidential"]
        widgets = {
            "body": forms.Textarea(attrs={
                "class": "form-control", "rows": 3, "placeholder": "Write a comment (optional if attaching a file)...",
            }),
            "attachment": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "is_confidential": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {
            "is_confidential": "Confidential - only visible to the Chair/Co-Chairs",
        }

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("body") and not cleaned.get("attachment"):
            raise forms.ValidationError("Write a comment or attach a file.")
        return cleaned
