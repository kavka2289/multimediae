from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from .models import User, TheoryPage, Question, ChoiceOption, MatchingPair


class UserRegistrationForm(forms.Form):
    ROLE_CHOICES = User.ROLE_CHOICES

    username = forms.CharField(max_length=150, label="Логин")
    first_name = forms.CharField(max_length=150, label="Имя")
    last_name = forms.CharField(max_length=150, label="Фамилия")
    role = forms.ChoiceField(choices=ROLE_CHOICES, label="Роль")

    password1 = forms.CharField(label="Пароль", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Повтор пароля", widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("password1")
        p2 = cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Пароли не совпадают.")
        return cleaned

    def clean_password1(self):
        p1 = self.cleaned_data.get("password1")
        if not p1:
            return p1
        # Валидаторы пароля можно оставить стандартные
        validate_password(p1)
        return p1

    def clean_username(self):
        username = self.cleaned_data.get("username")
        if not username:
            return username
        if User.objects.filter(username=username).exists():
            raise ValidationError("Пользователь с таким логином уже существует.")
        return username

    def save(self) -> User:
        cleaned = self.cleaned_data
        role = cleaned["role"]
        user = User(
            username=cleaned["username"],
            first_name=cleaned["first_name"],
            last_name=cleaned["last_name"],
            role=role,
        )
        user.set_password(cleaned["password1"])
        user.save()
        return user


class TheoryPageForm(forms.ModelForm):
    class Meta:
        model = TheoryPage
        fields = ["title", "text", "picture", "video", "animation", "audio", "is_hidden"]


class QuestionForm(forms.ModelForm):
    class Meta:
        model = Question
        fields = ["question_type", "prompt", "order", "points", "correct_text"]


class ChoiceOptionForm(forms.ModelForm):
    class Meta:
        model = ChoiceOption
        fields = ["option_text", "is_correct", "order"]


class MatchingPairForm(forms.ModelForm):
    class Meta:
        model = MatchingPair
        fields = ["left_text", "right_text", "order"]


ChoiceOptionFormSet = inlineformset_factory(
    Question,
    ChoiceOption,
    form=ChoiceOptionForm,
    fields=["option_text", "is_correct", "order"],
    extra=1,
    can_delete=True,
)

MatchingPairFormSet = inlineformset_factory(
    Question,
    MatchingPair,
    form=MatchingPairForm,
    fields=["left_text", "right_text", "order"],
    extra=2,
    can_delete=True,
)

