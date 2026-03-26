import json

from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.http import HttpRequest, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import (
    UserRegistrationForm,
    TheoryPageForm,
    QuestionForm,
    ChoiceOptionFormSet,
    MatchingPairFormSet,
)
from .models import (
    TheoryPage,
    Question,
    TestAttempt,
    TestAttemptAnswer,
    theory_default_if_missing,
)


def _teacher_required(user) -> bool:
    return user.is_authenticated and getattr(user, "is_teacher", False)


def _student_required(user) -> bool:
    return user.is_authenticated and getattr(user, "is_student", False)


@login_required
def home(request: HttpRequest):
    return render(request, "academy/home.html")


def register(request: HttpRequest):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            messages.success(request, "Пользователь успешно создан.")
            return redirect("home")
    else:
        form = UserRegistrationForm()

    return render(request, "registration/register.html", {"form": form})


def login_view(request: HttpRequest):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            auth_login(request, form.get_user())
            return redirect("home")
    else:
        form = AuthenticationForm(request)

    return render(request, "registration/login.html", {"form": form})


def logout_view(request: HttpRequest):
    auth_logout(request)
    return redirect("login")


@login_required
def theory_view(request: HttpRequest):
    theory = TheoryPage.objects.first()
    if theory is None:
        theory = theory_default_if_missing()

    if theory.is_hidden and not _teacher_required(request.user):
        messages.error(request, "Тема скрыта преподавателем.")
        return redirect("home")

    return render(request, "academy/theory.html", {"theory": theory})


@login_required
def teacher_theory_edit(request: HttpRequest):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")

    theory = TheoryPage.objects.first()
    if theory is None:
        theory = TheoryPage()

    if request.method == "POST":
        form = TheoryPageForm(request.POST, request.FILES, instance=theory)
        if form.is_valid():
            theory_obj = form.save(commit=False)
            theory_obj.updated_by = request.user
            theory_obj.save()
            messages.success(request, "Теория сохранена.")
            return redirect("theory")
    else:
        form = TheoryPageForm(instance=theory)

    return render(request, "academy/teacher/theory_edit.html", {"form": form, "theory": theory})


def _get_test_questions():
    # По условию тест содержит 3 вопроса.
    return list(Question.objects.order_by("order", "pk")[:3])


@login_required
def test_view(request: HttpRequest):
    if not _student_required(request.user):
        return HttpResponseForbidden("Доступ только студенту.")

    # Проверяем, что теория не скрыта (чтобы было логично для обучаемого).
    theory = TheoryPage.objects.first()
    if theory and theory.is_hidden:
        messages.error(request, "Тема скрыта преподавателем.")
        return redirect("home")

    questions = _get_test_questions()
    if not questions:
        messages.error(request, "В тесте пока нет вопросов. Подождите.")
        return redirect("home")

    attempt_id = request.session.get("attempt_id")
    attempt = None
    if attempt_id:
        attempt = TestAttempt.objects.filter(id=attempt_id, student=request.user).first()
    if attempt is None:
        attempt = TestAttempt.objects.create(student=request.user)
        request.session["attempt_id"] = attempt.id
    elif attempt.is_finished:
        return redirect("test_result")

    question_ids = [q.id for q in questions]
    answered_ids = set(attempt.answers.filter(question_id__in=question_ids).values_list("question_id", flat=True))

    next_question = None
    for q in questions:
        if q.id not in answered_ids:
            next_question = q
            break

    if next_question is None:
        return redirect("test_result")

    context = {
        "attempt": attempt,
        "question": next_question,
        "question_index": questions.index(next_question) + 1,
        "questions_total": len(questions),
    }
    if next_question.question_type == Question.TYPE_MATCH:
        # Список уникальных "правых" элементов для выбора в форме
        unique_rights = []
        for p in next_question.pairs.all():
            if p.right_text not in unique_rights:
                unique_rights.append(p.right_text)
        context["right_choices"] = unique_rights
    return render(request, "academy/student/test_question.html", context)


def _evaluate_text_question(question: Question, answer: str):
    student_answer = (answer or "").strip()
    correct = (student_answer.lower() == (question.correct_text or "").strip().lower())
    return correct, student_answer, question.points if correct else 0


def _evaluate_choice_question(question: Question, choice_id):
    try:
        choice_id_int = int(choice_id)
    except (TypeError, ValueError):
        choice_id_int = None

    option = None
    if choice_id_int is not None:
        option = question.choices.filter(id=choice_id_int).first()

    student_answer = option.option_text if option else ""
    correct = bool(option and option.is_correct)
    return correct, student_answer, question.points if correct else 0


def _evaluate_match_question(question: Question, post_data):
    pairs = list(question.pairs.all())

    mapping = {}
    correct = True
    for pair in pairs:
        selected = post_data.get(f"pair_{pair.id}", "")
        mapping[pair.left_text] = selected
        if selected != pair.right_text:
            correct = False

    student_answer = json.dumps(mapping, ensure_ascii=True)
    return correct, student_answer, question.points if correct else 0


@login_required
def test_answer(request: HttpRequest, question_id: int):
    if not _student_required(request.user):
        return HttpResponseForbidden("Доступ только студенту.")

    questions = _get_test_questions()
    question = get_object_or_404(Question, id=question_id)
    if question not in questions:
        messages.error(request, "Некорректный вопрос.")
        return redirect("test")

    attempt_id = request.session.get("attempt_id")
    attempt = None
    if attempt_id:
        attempt = TestAttempt.objects.filter(id=attempt_id, student=request.user).first()
    if attempt is None:
        attempt = TestAttempt.objects.create(student=request.user)
        request.session["attempt_id"] = attempt.id

    if attempt.is_finished:
        return redirect("test_result")

    already = attempt.answers.filter(question_id=question.id).first()
    if already:
        return redirect("test")

    if question.question_type == Question.TYPE_TEXT:
        is_correct, student_answer, awarded = _evaluate_text_question(question, request.POST.get("answer", ""))
    elif question.question_type == Question.TYPE_CHOICE:
        is_correct, student_answer, awarded = _evaluate_choice_question(question, request.POST.get("choice", None))
    elif question.question_type == Question.TYPE_MATCH:
        is_correct, student_answer, awarded = _evaluate_match_question(question, request.POST)
    else:
        is_correct, student_answer, awarded = False, "", 0

    TestAttemptAnswer.objects.create(
        attempt=attempt,
        question=question,
        student_answer=student_answer,
        is_correct=is_correct,
        awarded_points=awarded,
    )

    # Обновляем текущий счет
    attempt.score = sum(attempt.answers.values_list("awarded_points", flat=True))

    # Проверяем, ответили ли на все 3 вопроса
    question_ids = [q.id for q in questions]
    answered_ids = set(attempt.answers.filter(question_id__in=question_ids).values_list("question_id", flat=True))
    if set(question_ids).issubset(answered_ids):
        attempt.finished_at = timezone.now()
        attempt.save(update_fields=["score", "finished_at"])
        request.user.last_tested_at = timezone.now()
        request.user.points_total = attempt.score
        request.user.save(update_fields=["last_tested_at", "points_total"])
    else:
        attempt.save(update_fields=["score"])

    if is_correct:
        messages.success(request, "Верно! Ответ засчитан.")
    else:
        messages.error(request, "Неверно. Попробуйте следующий вопрос.")

    return redirect("test")


@login_required
def test_result(request: HttpRequest):
    if not _student_required(request.user):
        return HttpResponseForbidden("Доступ только студенту.")

    attempt_id = request.session.get("attempt_id")
    attempt = None
    if attempt_id:
        attempt = TestAttempt.objects.filter(id=attempt_id, student=request.user).first()
    if attempt is None:
        attempt = TestAttempt.objects.filter(student=request.user).order_by("-started_at").first()
    if attempt is None:
        messages.error(request, "Нет данных о попытке.")
        return redirect("test")

    questions = _get_test_questions()
    answers = {a.question_id: a for a in attempt.answers.all()}

    return render(
        request,
        "academy/student/test_result.html",
        {"attempt": attempt, "questions": questions, "answers": answers},
    )


@login_required
def teacher_questions_list(request: HttpRequest):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")
    questions = Question.objects.all().order_by("order", "pk")
    return render(request, "academy/teacher/questions_list.html", {"questions": questions})


@login_required
def teacher_questions_new(request: HttpRequest):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")

    if request.method == "POST":
        form = QuestionForm(request.POST)
        if form.is_valid():
            q = form.save()
            messages.success(request, "Вопрос создан. Теперь заполните вариант/соответствие.")
            return redirect("teacher_questions_edit", pk=q.pk)
    else:
        form = QuestionForm()

    return render(request, "academy/teacher/question_form.html", {"form": form, "question": None})


@login_required
def teacher_questions_edit(request: HttpRequest, pk: int):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")

    question = get_object_or_404(Question, id=pk)

    if request.method == "POST":
        form = QuestionForm(request.POST, instance=question)
        form_is_valid = form.is_valid()

        if form_is_valid:
            form.save()

            if question.question_type == Question.TYPE_CHOICE:
                choice_formset = ChoiceOptionFormSet(request.POST, instance=question)
                if choice_formset.is_valid():
                    choice_formset.save()
                    messages.success(request, "Вопрос сохранен.")
                    return redirect("teacher_questions_list")
            elif question.question_type == Question.TYPE_MATCH:
                match_formset = MatchingPairFormSet(request.POST, instance=question)
                if match_formset.is_valid():
                    match_formset.save()
                    messages.success(request, "Вопрос сохранен.")
                    return redirect("teacher_questions_list")
            else:
                messages.success(request, "Вопрос сохранен.")
                return redirect("teacher_questions_list")

        # Если форма не валидна - отрисовываем с ошибками
        if question.question_type == Question.TYPE_CHOICE:
            choice_formset = ChoiceOptionFormSet(request.POST, instance=question)
            match_formset = None
        elif question.question_type == Question.TYPE_MATCH:
            match_formset = MatchingPairFormSet(request.POST, instance=question)
            choice_formset = None
        else:
            choice_formset = None
            match_formset = None
    else:
        form = QuestionForm(instance=question)
        if question.question_type == Question.TYPE_CHOICE:
            choice_formset = ChoiceOptionFormSet(instance=question)
            match_formset = None
        elif question.question_type == Question.TYPE_MATCH:
            match_formset = MatchingPairFormSet(instance=question)
            choice_formset = None
        else:
            choice_formset = None
            match_formset = None

    return render(
        request,
        "academy/teacher/question_form.html",
        {
            "form": form,
            "question": question,
            "choice_formset": choice_formset,
            "match_formset": match_formset,
        },
    )


@login_required
def teacher_results_list(request: HttpRequest):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")

    attempts = TestAttempt.objects.select_related("student").prefetch_related("answers__question").order_by("-started_at")
    return render(request, "academy/teacher/results_list.html", {"attempts": attempts})


@login_required
def teacher_attempt_detail(request: HttpRequest, attempt_id: int):
    if not _teacher_required(request.user):
        return HttpResponseForbidden("Доступ только преподавателю.")

    attempt = get_object_or_404(TestAttempt, id=attempt_id)
    answers = attempt.answers.select_related("question").all()
    return render(request, "academy/teacher/attempt_detail.html", {"attempt": attempt, "answers": answers})

