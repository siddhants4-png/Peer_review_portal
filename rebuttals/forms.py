from django import forms

from .models import Rebuttal


class RebuttalForm(forms.ModelForm):
    class Meta:
        model = Rebuttal
        fields = ["content"]
        widgets = {
            "content": forms.Textarea(attrs={"class": "form-control", "rows": 10}),
        }
