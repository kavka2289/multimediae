from django.conf import settings
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    ROLE_STUDENT = "student"
    ROLE_TEACHER = "teacher"
    ROLE_CHOICES = [
        (ROLE_STUDENT, "Студент"),
        (ROLE_TEACHER, "Преподаватель"),
    ]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_STUDENT)
    last_tested_at = models.DateTimeField(null=True, blank=True)
    points_total = models.PositiveIntegerField(default=0)

    @property
    def is_teacher(self) -> bool:
        return self.role == self.ROLE_TEACHER

    @property
    def is_student(self) -> bool:
        return self.role == self.ROLE_STUDENT


class TheoryPage(models.Model):
    title = models.CharField(max_length=200, default="Теория")
    text = models.TextField()

    picture = models.ImageField(upload_to="theory/pictures/", null=True, blank=True)
    video = models.FileField(upload_to="theory/videos/", null=True, blank=True)
    animation = models.FileField(upload_to="theory/animations/", null=True, blank=True)
    audio = models.FileField(upload_to="theory/audio/", null=True, blank=True)

    is_hidden = models.BooleanField(default=False)

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_theory_pages",
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return self.title


class Question(models.Model):
    TYPE_TEXT = "text"
    TYPE_CHOICE = "choice"
    TYPE_MATCH = "match"
    QUESTION_TYPE_CHOICES = [
        (TYPE_TEXT, "Ввод ответа"),
        (TYPE_CHOICE, "Выбор варианта"),
        (TYPE_MATCH, "Соответствие"),
    ]

    question_type = models.CharField(max_length=10, choices=QUESTION_TYPE_CHOICES)
    prompt = models.TextField()
    order = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=1)

    # Для TYPE_TEXT: корректный ответ
    correct_text = models.CharField(max_length=255, blank=True, default="")

    def __str__(self) -> str:
        return f"{self.get_question_type_display()} #{self.pk}"

    class Meta:
        ordering = ["order", "pk"]


class ChoiceOption(models.Model):
    question = models.ForeignKey(Question, related_name="choices", on_delete=models.CASCADE)
    option_text = models.CharField(max_length=255)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return self.option_text


class MatchingPair(models.Model):
    question = models.ForeignKey(Question, related_name="pairs", on_delete=models.CASCADE)
    left_text = models.CharField(max_length=255)
    right_text = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "pk"]

    def __str__(self) -> str:
        return f"{self.left_text} -> {self.right_text}"


class TestAttempt(models.Model):
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="test_attempts",
        on_delete=models.CASCADE,
    )
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    score = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-started_at", "-pk"]

    def __str__(self) -> str:
        return f"Attempt {self.pk} by {self.student.username}"

    @property
    def is_finished(self) -> bool:
        return self.finished_at is not None


class TestAttemptAnswer(models.Model):
    attempt = models.ForeignKey(
        TestAttempt,
        related_name="answers",
        on_delete=models.CASCADE,
    )
    question = models.ForeignKey(Question, related_name="attempt_answers", on_delete=models.CASCADE)
    student_answer = models.TextField(blank=True, default="")
    is_correct = models.BooleanField(default=False)
    awarded_points = models.PositiveIntegerField(default=0)
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("attempt", "question")

    def __str__(self) -> str:
        return f"Attempt {self.attempt_id}: Q{self.question_id}"


def theory_default_if_missing() -> TheoryPage:
    """
    Небольшой helper на случай, если в проекте ещё не создали теорию вручную.
    """
    return TheoryPage.objects.create(
        title="Теория",
        text="Здесь появится теоретический материал. Преподаватель должен загрузить файлы.",
        updated_by=None,
    )

