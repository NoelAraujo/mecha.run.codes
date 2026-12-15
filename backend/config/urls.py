from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.academic import (
    OfferingListView,
    OfferingView,
    SubmissionCasesView,
    SubmissionFileView,
    SubmissionHistoryView,
    SubmissionView,
)
from apps.core.action_plans import (
    ActionPlanApprove,
    ActionPlanDetail,
    ExerciseListPublishPlanCreate,
)
from apps.core.administration import (
    AdminAccountDetail,
    AdminAccountInvite,
    AdminAccounts,
    AdminActivity,
)
from apps.core.api_tokens import (
    ApiTokenDetail,
    ApiTokenListCreate,
    CliAuthorizeView,
    CliTokenExchangeView,
    OfferingProgressView,
)
from apps.core.enrollments import EnrollmentByCode
from apps.core.exercise_lists import (
    ExerciseListDetail,
    ExerciseListItemDetail,
    ExerciseListItems,
    ExerciseListPublish,
    OfferingExerciseLists,
)
from apps.core.identity import google_callback, google_login
from apps.core.library import (
    LibraryFormats,
    LibraryOfferings,
    PublicExerciseCopy,
    PublicExerciseDetail,
    PublicExercises,
)
from apps.core.operations import AdministrationStatistics, AuditLogs, MailLogs
from apps.core.profile import (
    SessionEmailView,
    SessionPasswordView,
    SessionProfileView,
)
from apps.core.prompt_review import ExercisePromptReviewView, SubmissionPromptReviewView
from apps.core.recovery import RecoveryView, reset_password
from apps.core.reference_preflight import ReferencePreflightView
from apps.core.reference_runs import (
    ReferenceRunCancel,
    ReferenceRunDetail,
    ReferenceRuns,
)
from apps.core.sessions import LoginView, LogoutView, SessionTokenView
from apps.core.stats import (
    AdministrationHistoryStatistics,
    OfferingHistoryStatistics,
)
from apps.core.student_preview import StudentAuxiliaryFileView, StudentPreviewView
from apps.core.submission_bundle import (
    SubmissionBundleView,
    SubmissionItemBundleView,
)
from apps.core.submission_comments import SubmissionComments
from apps.core.submissions import UploadView
from apps.core.support import (
    AlertDetail,
    AlertListCreate,
    QuestionDetail,
    QuestionListCreate,
    TicketClose,
    TicketDetail,
    TicketListCreate,
    TicketSolve,
)
from apps.core.teaching import (
    CourseDetail,
    CourseList,
    TeachingArchivedExercises,
    TeachingCatalog,
    TeachingEnrollments,
    TeachingExerciseArchive,
    TeachingExerciseConfig,
    TeachingExerciseDetail,
    TeachingExerciseList,
    TeachingFormats,
    TeachingOfferingDetail,
    TeachingOfferings,
    TeachingProfile,
    UniversityDetail,
    UniversityList,
)
from apps.core.teaching_assets import (
    TeachingAuxiliaryFileDetail,
    TeachingAuxiliaryFiles,
    TeachingCaseCTestSuite,
    TeachingCaseDetail,
    TeachingCaseFileDetail,
    TeachingCaseFiles,
    TeachingCases,
)
from apps.core.teaching_class_flows import (
    ExerciseCasesZip,
    OfferingEnrollmentCodeRotate,
    OfferingResultsCsv,
    TeachingEnrollmentsBulk,
)
from apps.core.teaching_jobs import (
    CaseImportView,
    TeachingJobDetail,
    TeachingJobDownload,
    TeachingJobRetry,
    TeachingJobs,
)
from apps.core.admin_languages import (
    AdminLanguageBuildView,
    AdminLanguageDetailView,
    AdminLanguagesBulkView,
    AdminLanguagesRefreshVersionsView,
    AdminLanguagesView,
)
from apps.core.smtp_config import AdminSmtpConfigView, AdminSmtpTestView
from apps.core.teaching_mail import TeachingMail
from apps.core.teaching_results import (
    ExerciseResults,
    ResultsCsv,
    SubmissionsZip,
    TeachingGrade,
    TeachingRequeue,
)
from apps.core.teaching_reuse import TeachingExerciseSources
from apps.core.teaching_suite import TeachingTestSuite
from apps.core.views import ReadinessView, metrics
from apps.core.zip_views import ZipInspectView, ZipProfileView

urlpatterns = [
    path(
        "api/v1/exercises/<int:pk>/teaching/jobs/<int:job_id>/retry",
        TeachingJobRetry.as_view(),
    ),
    path("api/v1/administration/accounts", AdminAccounts.as_view()),
    path("api/v1/administration/statistics", AdministrationStatistics.as_view()),
    path(
        "api/v1/administration/statistics/history",
        AdministrationHistoryStatistics.as_view(),
    ),
    path("api/v1/administration/logs", AuditLogs.as_view()),
    path("api/v1/administration/mail-logs", MailLogs.as_view()),
    path(
        "api/v1/administration/accounts/<path:email>/invite",
        AdminAccountInvite.as_view(),
    ),
    path("api/v1/administration/accounts/<path:email>", AdminAccountDetail.as_view()),
    path("api/v1/administration/activity", AdminActivity.as_view()),
    path("api/v1/administration/smtp", AdminSmtpConfigView.as_view()),
    path("api/v1/administration/smtp/test", AdminSmtpTestView.as_view()),
    path("api/v1/administration/languages", AdminLanguagesView.as_view()),
    path("api/v1/administration/languages/bulk", AdminLanguagesBulkView.as_view()),
    path(
        "api/v1/administration/languages/refresh-versions",
        AdminLanguagesRefreshVersionsView.as_view(),
    ),
    path(
        "api/v1/administration/languages/<int:pk>/build",
        AdminLanguageBuildView.as_view(),
    ),
    path("api/v1/administration/languages/<int:pk>", AdminLanguageDetailView.as_view()),
    path(
        "api/v1/offerings/<int:pk>/teaching/statistics/history",
        OfferingHistoryStatistics.as_view(),
    ),
    path(
        "api/v1/offerings/<int:pk>/teaching/archived",
        TeachingArchivedExercises.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/archive", TeachingExerciseArchive.as_view()
    ),
    path(
        "api/v1/offerings/<int:pk>/teaching/sources", TeachingExerciseSources.as_view()
    ),
    path("api/v1/offerings/<int:pk>/teaching/mail", TeachingMail.as_view()),
    path(
        "api/v1/offerings/<int:pk>/teaching/results.csv",
        OfferingResultsCsv.as_view(),
    ),
    path(
        "api/v1/offerings/<int:pk>/teaching/enrollment-code/rotate",
        OfferingEnrollmentCodeRotate.as_view(),
    ),
    path("api/v1/library/exercises", PublicExercises.as_view()),
    path("api/v1/library/exercises/<int:pk>", PublicExerciseDetail.as_view()),
    path("api/v1/library/exercises/<int:pk>/copy", PublicExerciseCopy.as_view()),
    path("api/v1/library/formats", LibraryFormats.as_view()),
    path("api/v1/library/offerings", LibraryOfferings.as_view()),
    path("api/v1/teaching/profile", TeachingProfile.as_view()),
    path("api/v1/teaching/catalog", TeachingCatalog.as_view()),
    path("api/v1/offerings/<int:pk>/teaching/formats", TeachingFormats.as_view()),
    path("api/v1/exercises/<int:pk>/teaching/config", TeachingExerciseConfig.as_view()),
    path(
        "api/v1/exercises/<int:pk>/teaching/reference-preflight",
        ReferencePreflightView.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/reference-runs",
        ReferenceRuns.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/reference-runs/<int:run_id>",
        ReferenceRunDetail.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/reference-runs/<int:run_id>/cancel",
        ReferenceRunCancel.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/test-suite",
        TeachingTestSuite.as_view(),
    ),
    path("api/v1/exercises/<int:pk>/teaching/cases", TeachingCases.as_view()),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases.zip",
        ExerciseCasesZip.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases/import",
        CaseImportView.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases/<int:case_id>",
        TeachingCaseDetail.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases/<int:case_id>/files",
        TeachingCaseFiles.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases/<int:case_id>/ctest-suite",
        TeachingCaseCTestSuite.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/cases/<int:case_id>/files/<int:file_id>",
        TeachingCaseFileDetail.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/auxiliary/<int:file_id>",
        TeachingAuxiliaryFileDetail.as_view(),
    ),
    path("api/v1/exercises/<int:pk>/teaching/jobs", TeachingJobs.as_view()),
    path(
        "api/v1/exercises/<int:pk>/teaching/jobs/<int:job_id>",
        TeachingJobDetail.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/jobs/<int:job_id>/download",
        TeachingJobDownload.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/auxiliary", TeachingAuxiliaryFiles.as_view()
    ),
    path("api/v1/exercises/<int:pk>/teaching/results", ExerciseResults.as_view()),
    path("api/v1/exercises/<int:pk>/teaching/results.csv", ResultsCsv.as_view()),
    path(
        "api/v1/exercises/<int:pk>/teaching/submissions.zip", SubmissionsZip.as_view()
    ),
    path("api/v1/submissions/<int:pk>/teaching/grade", TeachingGrade.as_view()),
    path("api/v1/submissions/<int:pk>/teaching/requeue", TeachingRequeue.as_view()),
    path("api/v1/administration/universities", UniversityList.as_view()),
    path("api/v1/administration/universities/<int:pk>", UniversityDetail.as_view()),
    path("api/v1/administration/courses", CourseList.as_view()),
    path("api/v1/administration/courses/<int:pk>", CourseDetail.as_view()),
    path("api/v1/teaching/offerings", TeachingOfferings.as_view()),
    path("api/v1/teaching/offerings/<int:pk>", TeachingOfferingDetail.as_view()),
    path("api/v1/enrollments", EnrollmentByCode.as_view(), name="enrollments"),
    path("api/v1/offerings/<int:pk>/enrollments", TeachingEnrollments.as_view()),
    path(
        "api/v1/offerings/<int:pk>/enrollments/bulk",
        TeachingEnrollmentsBulk.as_view(),
    ),
    path("api/v1/offerings", OfferingListView.as_view()),
    path("api/v1/offerings/<int:pk>/exercises", TeachingExerciseList.as_view()),
    path(
        "api/v1/offerings/<int:pk>/exercise-lists",
        OfferingExerciseLists.as_view(),
    ),
    path("api/v1/exercise-lists/<int:pk>", ExerciseListDetail.as_view()),
    path("api/v1/exercise-lists/<int:pk>/items", ExerciseListItems.as_view()),
    path(
        "api/v1/exercise-lists/<int:pk>/items/<int:exercise_id>",
        ExerciseListItemDetail.as_view(),
    ),
    path("api/v1/exercise-lists/<int:pk>/publish", ExerciseListPublish.as_view()),
    path(
        "api/v1/exercise-lists/<int:pk>/publish-plans",
        ExerciseListPublishPlanCreate.as_view(),
    ),
    path("api/v1/action-plans/<uuid:pk>", ActionPlanDetail.as_view()),
    path("api/v1/action-plans/<uuid:pk>/approve", ActionPlanApprove.as_view()),
    path("api/v1/auth/tokens", ApiTokenListCreate.as_view()),
    path("api/v1/auth/tokens/<int:pk>", ApiTokenDetail.as_view()),
    path("api/v1/auth/cli/authorize", CliAuthorizeView.as_view()),
    path("api/v1/auth/cli/token", CliTokenExchangeView.as_view()),
    path("api/v1/offerings/<int:pk>/progress", OfferingProgressView.as_view()),
    path("api/v1/exercises/<int:pk>/student-view", StudentPreviewView.as_view()),
    path(
        "api/v1/exercises/<int:pk>/auxiliary/<int:file_id>",
        StudentAuxiliaryFileView.as_view(),
    ),
    path("api/v1/exercises/<int:pk>/history", SubmissionHistoryView.as_view()),
    path(
        "api/v1/exercises/<int:pk>/submission-bundle",
        SubmissionBundleView.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/teaching/prompt-review",
        ExercisePromptReviewView.as_view(),
    ),
    path(
        "api/v1/submissions/<int:pk>/teaching/prompt-review",
        SubmissionPromptReviewView.as_view(),
    ),
    path("api/v1/submissions/<int:pk>/cases", SubmissionCasesView.as_view()),
    path(
        "api/v1/exercises/<int:pk>/submissions",
        UploadView.as_view(),
        name="submission-upload",
    ),
    path("api/v1/session/recovery", RecoveryView.as_view(), name="recovery"),
    path(
        "api/v1/session/profile", SessionProfileView.as_view(), name="session-profile"
    ),
    path(
        "api/v1/session/password",
        SessionPasswordView.as_view(),
        name="session-password",
    ),
    path(
        "api/v1/session/email",
        SessionEmailView.as_view(),
        name="session-email",
    ),
    path("api/v1/session/reset", reset_password, name="reset-password"),
    path("api/v1/session/google", google_login, name="google-login"),
    path("api/v1/session/google/callback", google_callback, name="google-callback"),
    path("api/v1/offerings/<int:pk>", OfferingView.as_view(), name="offering"),
    path(
        "api/v1/exercises/<int:pk>", TeachingExerciseDetail.as_view(), name="exercise"
    ),
    path(
        "api/v1/teaching/exercises/<int:pk>/zip-profile",
        ZipProfileView.as_view(),
    ),
    path(
        "api/v1/exercises/<int:pk>/submissions/inspect",
        ZipInspectView.as_view(),
    ),
    path(
        "api/v1/submissions/<int:pk>/comments",
        SubmissionComments.as_view(),
    ),
    path("api/v1/submissions/<int:pk>", SubmissionView.as_view(), name="submission"),
    path(
        "api/v1/submissions/<int:pk>/bundle",
        SubmissionItemBundleView.as_view(),
        name="submission-bundle",
    ),
    path(
        "api/v1/submissions/<int:pk>/file",
        SubmissionFileView.as_view(),
        name="submission-file",
    ),
    path("api/v1/session/csrf", SessionTokenView.as_view(), name="csrf-token"),
    path("api/v1/session/login", LoginView.as_view(), name="login"),
    path("api/v1/session/logout", LogoutView.as_view(), name="logout"),
    path("api/v1/faq", QuestionListCreate.as_view(), name="faq"),
    path("api/v1/faq/<int:pk>", QuestionDetail.as_view(), name="faq-detail"),
    path("api/v1/tickets", TicketListCreate.as_view(), name="tickets"),
    path("api/v1/tickets/<int:pk>", TicketDetail.as_view(), name="ticket"),
    path("api/v1/tickets/<int:pk>/close", TicketClose.as_view(), name="ticket-close"),
    path("api/v1/tickets/<int:pk>/solve", TicketSolve.as_view(), name="ticket-solve"),
    path("api/v1/alerts", AlertListCreate.as_view(), name="alerts"),
    path("api/v1/alerts/<int:pk>", AlertDetail.as_view(), name="alert"),
    path("internal/metrics", metrics, name="metrics"),
    path("api/v1/ready", ReadinessView.as_view(), name="readiness"),
    path("api/v1/health", include("apps.core.urls")),
    path("api/schema", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"
    ),
]
