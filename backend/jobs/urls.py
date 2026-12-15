from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    IntegrityFlagView,
    InterviewSlotsView,
    JobApplicationViewSet,
    JobPostingViewSet,
    AllMeetingsView,
    BookMeetingView,
    CancelMeetingView,
    GoogleCalendarCallbackView,
    GoogleCalendarConnectView,
    GoogleCalendarDisconnectView,
    GoogleCalendarStatusView,
    MyMeetingsView,
    OfferLetterView,
    OnboardingPlanView,
    OnboardingQuizView,
    RecruitingScreenView,
    TechnicalSessionView,
    TechnicalSessionsListView,
    TechnicalSubmitView,
    VoiceAnswerView,
    VoiceScreenView,
    VoiceSessionsListView,
    SendAIInterviewLinkView,
    CandidateInterviewInfoView,
    CandidateInterviewStartView,
    CandidateInterviewAnswerView,
)

router = DefaultRouter()
router.register("jobs", JobPostingViewSet, basename="job")
router.register("applications", JobApplicationViewSet, basename="application")

urlpatterns = [
    path("recruiting/screen/", RecruitingScreenView.as_view(), name="recruiting-screen"),
    path("recruiting/voice/start/", VoiceScreenView.as_view(), name="voice-screen-start"),
    path("recruiting/voice/answer/", VoiceAnswerView.as_view(), name="voice-screen-answer"),
    path("recruiting/voice/sessions/", VoiceSessionsListView.as_view(), name="voice-sessions"),
    path(
        "recruiting/technical/sessions/",
        TechnicalSessionsListView.as_view(),
        name="technical-sessions",
    ),
    path("recruiting/integrity/", IntegrityFlagView.as_view(), name="interview-integrity"),
    path("recruiting/technical/start/", TechnicalSessionView.as_view(), name="technical-start"),
    path("recruiting/technical/submit/", TechnicalSubmitView.as_view(), name="technical-submit"),
    path("recruiting/slots/", InterviewSlotsView.as_view(), name="interview-slots"),
    path("recruiting/offer/", OfferLetterView.as_view(), name="recruiting-offer"),
    path(
        "recruiting/ai-interview-link/",
        SendAIInterviewLinkView.as_view(),
        name="ai-interview-link",
    ),
    path(
        "candidate/interview/<str:token>/",
        CandidateInterviewInfoView.as_view(),
        name="candidate-interview-info",
    ),
    path(
        "candidate/interview/<str:token>/start/",
        CandidateInterviewStartView.as_view(),
        name="candidate-interview-start",
    ),
    path(
        "candidate/interview/<str:token>/answer/",
        CandidateInterviewAnswerView.as_view(),
        name="candidate-interview-answer",
    ),
    path("onboarding/plans/", OnboardingPlanView.as_view(), name="onboarding-plans"),
    path("onboarding/quiz/", OnboardingQuizView.as_view(), name="onboarding-quiz"),
    path("meetings/mine/", MyMeetingsView.as_view(), name="meetings-mine"),
    path("meetings/all/", AllMeetingsView.as_view(), name="meetings-all"),
    path("meetings/book/", BookMeetingView.as_view(), name="meetings-book"),
    path("meetings/<int:pk>/cancel/", CancelMeetingView.as_view(), name="meetings-cancel"),
    path(
        "meetings/google/status/",
        GoogleCalendarStatusView.as_view(),
        name="google-calendar-status",
    ),
    path(
        "meetings/google/connect/",
        GoogleCalendarConnectView.as_view(),
        name="google-calendar-connect",
    ),
    path(
        "meetings/google/callback/",
        GoogleCalendarCallbackView.as_view(),
        name="google-calendar-callback",
    ),
    path(
        "meetings/google/disconnect/",
        GoogleCalendarDisconnectView.as_view(),
        name="google-calendar-disconnect",
    ),
    path("", include(router.urls)),
]
