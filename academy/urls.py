from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("theory/", views.theory_view, name="theory"),
    path("teacher/theory/", views.teacher_theory_edit, name="teacher_theory_edit"),
    path("test/", views.test_view, name="test"),
    path("test/answer/<int:question_id>/", views.test_answer, name="test_answer"),
    path("test/result/", views.test_result, name="test_result"),
    path("teacher/questions/", views.teacher_questions_list, name="teacher_questions_list"),
    path("teacher/questions/new/", views.teacher_questions_new, name="teacher_questions_new"),
    path("teacher/questions/<int:pk>/edit/", views.teacher_questions_edit, name="teacher_questions_edit"),
    path("teacher/results/", views.teacher_results_list, name="teacher_results_list"),
    path("teacher/results/<int:attempt_id>/", views.teacher_attempt_detail, name="teacher_attempt_detail"),
]

