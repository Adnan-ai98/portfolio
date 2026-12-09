from django import forms
from django.core import signing

from .models import ContactMessage

TOKEN_SALT = "contact-form-timestamp"
MIN_SECONDS = 3  # humans need more than this to fill the form
MAX_AGE = 60 * 60 * 24  # a form left open for a day must be reloaded


class ContactForm(forms.ModelForm):
    """
    Public contact form with two proportionate anti-spam measures:
    a hidden honeypot field and a signed render timestamp.
    """

    website = forms.CharField(
        required=False, label="Leave this field empty",
        widget=forms.TextInput(attrs={"autocomplete": "off", "tabindex": "-1"}),
    )
    form_token = forms.CharField(widget=forms.HiddenInput)

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "subject", "message"]
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name", "maxlength": 120}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "subject": forms.TextInput(attrs={"maxlength": 200}),
            "message": forms.Textarea(attrs={"rows": 6, "maxlength": 5000}),
        }
        labels = {"name": "Your name", "email": "Your email"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial["form_token"] = signing.TimestampSigner(salt=TOKEN_SALT).sign("contact")
        self.is_spam = False

    def clean_name(self):
        return " ".join(self.cleaned_data["name"].split())

    def clean_subject(self):
        return " ".join(self.cleaned_data["subject"].split())

    def clean_message(self):
        message = self.cleaned_data["message"].strip()
        if len(message) < 10:
            raise forms.ValidationError("Please write a slightly longer message (at least 10 characters).")
        return message

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("website"):
            self.is_spam = True
        token = cleaned.get("form_token") or self.data.get("form_token", "")
        signer = signing.TimestampSigner(salt=TOKEN_SALT)
        try:
            signer.unsign(token, max_age=MAX_AGE)
        except signing.SignatureExpired:
            raise forms.ValidationError("This form expired. Please reload the page and try again.") from None
        except signing.BadSignature:
            raise forms.ValidationError("Something went wrong. Please reload the page and try again.") from None
        else:
            try:
                signer.unsign(token, max_age=MIN_SECONDS)
                self.is_spam = True  # submitted faster than a human could type
            except signing.SignatureExpired:
                pass
        return cleaned
