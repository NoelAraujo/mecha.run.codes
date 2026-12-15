from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .academic import (
    AcademicView,
    ExerciseData,
    ExerciseListView,
    ExerciseView,
    OfferingData,
)
from .access import IsInstitutionAdmin
from .models import (
    ExerciseCaseWeight,
    ExerciseListItem,
    ExercisePromptReview,
    ExerciseSubmissionLimit,
    ExerciseZipProfile,
    LegacyAlert,
    LegacyAllowedFile,
    LegacyCaseResult,
    LegacyCompilationFile,
    LegacyCourse,
    LegacyEnrollment,
    LegacyExercise,
    LegacyExerciseAllowedFile,
    LegacyExerciseCase,
    LegacyExerciseCaseFile,
    LegacyOffering,
    LegacySubmission,
    LegacyUniversity,
    LegacyUser,
    ReferenceRun,
    TeachingJob,
)
from .submission_limits import (
    MAX_SUBMISSION_LIMIT,
    exercise_submission_limit,
    save_exercise_submission_limit,
)


class UniversityData(serializers.ModelSerializer):
    class Meta:
        model = LegacyUniversity
        fields = (
            "id",
            "abbreviation",
            "name",
            "student_identifier_text",
            "type",
            "state",
        )


class CourseData(serializers.ModelSerializer):
    class Meta:
        model = LegacyCourse
        fields = ("id", "code", "title", "university_id")

    def validate_university_id(self, value):
        if not LegacyUniversity.objects.filter(pk=value).exists():
            raise ValidationError("Selecione uma instituição existente.")
        return value


class UniversityList(generics.ListCreateAPIView):
    permission_classes = (IsAuthenticated, IsInstitutionAdmin)
    serializer_class = UniversityData
    queryset = LegacyUniversity.objects.order_by("name", "id")


class UniversityDetail(generics.RetrieveUpdateAPIView):
    permission_classes = UniversityList.permission_classes
    serializer_class = UniversityData
    queryset = UniversityList.queryset


class CourseList(generics.ListCreateAPIView):
    permission_classes = UniversityList.permission_classes
    serializer_class = CourseData
    queryset = LegacyCourse.objects.order_by("code", "id")


class CourseDetail(generics.RetrieveUpdateAPIView):
    permission_classes = UniversityList.permission_classes
    serializer_class = CourseData
    queryset = CourseList.queryset


class TeachingProfileData(serializers.Serializer):
    can_create_offerings = serializers.BooleanField()
    is_admin = serializers.BooleanField()
    email = serializers.EmailField()


class TeachingProfile(AcademicView):
    @extend_schema(responses=TeachingProfileData)
    def get(self, request):
        account = self.account(request)
        return Response(
            {
                "can_create_offerings": account.type >= 2,
                "is_admin": account.type >= 3,
                "email": account.email,
            }
        )


class TeachingCatalogData(serializers.Serializer):
    universities = UniversityData(many=True)
    courses = CourseData(many=True)


class TeachingCatalog(AcademicView):
    @extend_schema(responses=TeachingCatalogData)
    def get(self, request):
        account = self.account(request)
        if (
            account.type < 2
            and not LegacyEnrollment.objects.filter(
                user=account, role=2, banned=False
            ).exists()
        ):
            raise PermissionDenied
        return Response(
            TeachingCatalogData(
                {
                    "universities": UniversityList.queryset.all(),
                    "courses": CourseList.queryset.all(),
                }
            ).data
        )


class AllowedFormatData(serializers.ModelSerializer):
    class Meta:
        model = LegacyAllowedFile
        fields = ("id", "name", "extension")


def available_formats():
    return (
        LegacyAllowedFile.objects.filter(available=True)
        .exclude(extension__iexact="zip")
        .order_by("name", "id")
    )


class TeachingFormats(AcademicView):
    @extend_schema(responses=AllowedFormatData(many=True))
    def get(self, request, pk):
        require_teacher(self.access(request, pk))
        return Response(AllowedFormatData(available_formats(), many=True).data)


class OfferingInput(serializers.ModelSerializer):
    class Meta:
        model = LegacyOffering
        fields = (
            "id",
            "course",
            "year",
            "term",
            "classroom",
            "end_date",
            "visible_to_enroll",
            "enrollment_code",
        )

    def create(self, validated_data):
        return LegacyOffering.objects.create(
            max_students=0, max_exercises=0, **validated_data
        )


class TeachingOfferings(AcademicView):
    @extend_schema(request=OfferingInput, responses={201: OfferingData})
    def post(self, request):
        account = self.account(request)
        if account.type < 2:
            raise PermissionDenied
        data = OfferingInput(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                offering = data.save()
                LegacyEnrollment.objects.create(
                    offering=offering, user=account, role=2, banned=False
                )
        except IntegrityError as error:
            raise ValidationError(
                "Não foi possível criar uma turma distinta."
            ) from error
        return Response(OfferingData(offering).data, status=201)


def require_teacher(access):
    if not access.can_read_offering():
        raise Http404
    if not (access.is_admin or access.role == 2):
        raise PermissionDenied


class OfferingSettings(OfferingInput):
    can_edit = serializers.BooleanField(read_only=True)
    can_view_enrollments = serializers.BooleanField(read_only=True)
    can_delete = serializers.BooleanField(read_only=True)
    delete_confirmation = serializers.CharField(read_only=True)
    deliveries = serializers.IntegerField(read_only=True)

    class Meta(OfferingInput.Meta):
        fields = (
            *OfferingInput.Meta.fields,
            "can_edit",
            "can_view_enrollments",
            "can_delete",
            "delete_confirmation",
            "deliveries",
        )


class OfferingDeleteInput(serializers.Serializer):
    confirmation = serializers.CharField(
        max_length=32, allow_blank=False, trim_whitespace=True
    )


class TeachingOfferingDetail(AcademicView):
    @extend_schema(responses=OfferingSettings)
    def get(self, request, pk):
        access = self.access(request, pk)
        if not access.can_read_offering():
            raise Http404
        offering = get_object_or_404(LegacyOffering, pk=pk)
        can_edit = access.is_admin or access.role == 2
        deliveries = LegacySubmission.objects.filter(exercise__offering_id=pk).count()
        if not can_edit:
            offering.enrollment_code = None
        return Response(
            {
                **OfferingInput(offering).data,
                "can_edit": can_edit,
                "can_view_enrollments": access.can_manage_offering(),
                "can_delete": can_edit and deliveries == 0,
                "delete_confirmation": f"T{offering.pk}",
                "deliveries": deliveries,
            }
        )

    @extend_schema(request=OfferingInput, responses=OfferingData)
    def patch(self, request, pk):
        require_teacher(self.access(request, pk))
        offering = get_object_or_404(LegacyOffering, pk=pk)
        data = OfferingInput(offering, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        return Response(OfferingData(data.save()).data)

    @extend_schema(request=OfferingDeleteInput, responses={204: None})
    def delete(self, request, pk):
        """Delete an empty class, refusing to cascade over submissions.

        The legacy schema declares ``ON DELETE CASCADE`` from offerings to
        exercises and from exercises to commits. A bare delete would silently
        erase every delivery of the class. This endpoint checks for ``commits``
        first and answers 409 without writing anything. When the class has no
        deliveries, enrollments, exercises (with their cases, files and links)
        and alerts are removed in one transaction.
        """
        require_teacher(self.access(request, pk))
        form = OfferingDeleteInput(data=request.data)
        form.is_valid(raise_exception=True)
        expected = f"T{pk}"
        if form.validated_data["confirmation"].upper() != expected.upper():
            raise ValidationError(
                {
                    "confirmation": (
                        f"Digite o código da turma ({expected}) para confirmar "
                        "a exclusão."
                    )
                }
            )
        with transaction.atomic():
            offering = get_object_or_404(
                LegacyOffering.objects.select_for_update(), pk=pk
            )
            # Lock the exercises too: a concurrent submission insertion takes a
            # key-share lock on the referenced exercise and waits for us.
            exercise_ids = list(
                LegacyExercise.objects.select_for_update()
                .filter(offering_id=pk)
                .values_list("pk", flat=True)
            )
            deliveries = LegacySubmission.objects.filter(
                exercise_id__in=exercise_ids
            ).count()
            if deliveries:
                return Response(
                    {
                        "detail": (
                            f"Esta turma tem {deliveries} entrega(s) e não pode "
                            "ser excluída. Nada foi apagado. Arquive a turma ou "
                            "remova as entregas antes."
                        ),
                        "deliveries": deliveries,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            LegacyAlert.objects.filter(offering=offering).delete()
            LegacyEnrollment.objects.filter(offering=offering).delete()
            # Remove the links explicitly instead of trusting the database
            # cascade: the legacy schema cascades from exercises to commits,
            # and the ORM relations use DO_NOTHING for most of them.
            case_ids = list(
                LegacyExerciseCase.objects.filter(
                    exercise_id__in=exercise_ids
                ).values_list("pk", flat=True)
            )
            LegacyCaseResult.objects.filter(exercise_case_id__in=case_ids).delete()
            LegacyExerciseCaseFile.objects.filter(
                exercise_case_id__in=case_ids
            ).delete()
            ExerciseCaseWeight.objects.filter(exercise_case_id__in=case_ids).delete()
            LegacyExerciseCase.objects.filter(pk__in=case_ids).delete()
            LegacyCompilationFile.objects.filter(exercise_id__in=exercise_ids).delete()
            LegacyExerciseAllowedFile.objects.filter(
                exercise_id__in=exercise_ids
            ).delete()
            TeachingJob.objects.filter(exercise_id__in=exercise_ids).delete()
            ReferenceRun.objects.filter(exercise_id__in=exercise_ids).delete()
            ExerciseZipProfile.objects.filter(exercise_id__in=exercise_ids).delete()
            ExercisePromptReview.objects.filter(exercise_id__in=exercise_ids).delete()
            ExerciseSubmissionLimit.objects.filter(
                exercise_id__in=exercise_ids
            ).delete()
            ExerciseListItem.objects.filter(exercise_id__in=exercise_ids).delete()
            LegacyExercise.objects.filter(pk__in=exercise_ids).delete()
            offering.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EnrollmentData(serializers.Serializer):
    email = serializers.EmailField(source="user_email_id")
    role = serializers.IntegerField(min_value=0, max_value=2)
    banned = serializers.BooleanField(default=False)


class TeachingEnrollments(AcademicView):
    @extend_schema(responses=EnrollmentData(many=True))
    def get(self, request, pk):
        if not self.access(request, pk).can_manage_offering():
            raise Http404
        members = (
            LegacyEnrollment.objects.filter(offering_id=pk)
            .select_related("user")
            .order_by("user__email")
        )
        return Response(EnrollmentData(members, many=True).data)

    @extend_schema(request=EnrollmentData, responses=EnrollmentData)
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        data = EnrollmentData(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        email = values["user_email_id"]
        target_user = get_object_or_404(LegacyUser, email=email, confirmed=True)
        with transaction.atomic():
            # Serialize updates within a class, including initial enrollment.
            get_object_or_404(LegacyOffering.objects.select_for_update(), pk=pk)
            members = LegacyEnrollment.objects.filter(offering_id=pk)
            current = members.filter(user=target_user).first()
            if not access.is_admin and (
                values["role"] == 2 or (current and current.role == 2)
            ):
                raise PermissionDenied
            removing_teacher = (
                current
                and current.role == 2
                and (values["role"] != 2 or values["banned"])
            )
            if (
                removing_teacher
                and not members.filter(role=2, banned=False)
                .exclude(pk=current.pk)
                .exists()
            ):
                raise ValidationError("A turma precisa manter um professor ativo.")
            member, _ = members.update_or_create(
                user=target_user,
                defaults={
                    "role": values["role"],
                    "banned": values["banned"],
                    "offering_id": pk,
                },
            )
        return Response(EnrollmentData(member).data)


class ExerciseInput(serializers.ModelSerializer):
    allowed_files = serializers.PrimaryKeyRelatedField(
        queryset=LegacyAllowedFile.objects.filter(available=True),
        many=True,
        write_only=True,
    )
    max_submissions = serializers.IntegerField(
        min_value=1,
        max_value=MAX_SUBMISSION_LIMIT,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = LegacyExercise
        fields = (
            "id",
            "title",
            "description",
            "type",
            "open_date",
            "deadline",
            "show_before_opening",
            "markdown",
            "public",
            "allowed_files",
            "max_submissions",
        )

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["max_submissions"] = exercise_submission_limit(instance)
        return data

    def validate(self, attrs):
        # PostgreSQL returns these legacy wall-clock columns without timezone information.
        for field in ("open_date", "deadline"):
            value = attrs.get(field, getattr(self.instance, field, None))
            if value is not None and timezone.is_naive(value):
                attrs[field] = timezone.make_aware(
                    value, timezone.get_default_timezone()
                )
        opening = attrs.get("open_date", getattr(self.instance, "open_date", None))
        deadline = attrs.get("deadline", getattr(self.instance, "deadline", None))
        if opening is None or deadline is None or opening >= deadline:
            raise ValidationError("A abertura deve anteceder o prazo.")
        if attrs.get("type", getattr(self.instance, "type", 0)) not in (0, 1):
            raise ValidationError({"type": "Tipo de exercício inválido."})
        if "allowed_files" in attrs and not attrs["allowed_files"]:
            raise ValidationError({"allowed_files": "Selecione ao menos um formato."})
        return attrs

    @transaction.atomic
    def save(self, **kwargs):
        allowed = self.validated_data.pop("allowed_files", None)
        has_limit = "max_submissions" in self.validated_data
        max_submissions = self.validated_data.pop("max_submissions", None)
        exercise = super().save(**kwargs)
        if allowed is not None:
            LegacyExerciseAllowedFile.objects.filter(exercise=exercise).delete()
            LegacyExerciseAllowedFile.objects.bulk_create(
                LegacyExerciseAllowedFile(exercise=exercise, allowed_file=file)
                for file in dict.fromkeys(allowed)
            )
        if has_limit:
            save_exercise_submission_limit(exercise, max_submissions)
        return exercise


class ExerciseSettings(ExerciseInput):
    allowed_files = serializers.ListField(
        child=serializers.IntegerField(), read_only=True
    )


class TeachingExerciseConfig(AcademicView):
    @extend_schema(responses=ExerciseSettings)
    def get(self, request, pk):
        exercise = get_object_or_404(
            LegacyExercise.objects.select_related("submission_limit"),
            pk=pk,
            removed=False,
            ghost=False,
        )
        require_teacher(self.access(request, exercise.offering_id))
        allowed_files = LegacyExerciseAllowedFile.objects.filter(
            exercise=exercise, allowed_file__isnull=False
        ).values_list("allowed_file_id", flat=True)
        return Response(
            {**ExerciseInput(exercise).data, "allowed_files": list(allowed_files)}
        )


class TeachingExerciseList(ExerciseListView):
    @extend_schema(request=ExerciseInput, responses={201: ExerciseInput})
    def post(self, request, pk):
        access = self.access(request, pk)
        require_teacher(access)
        get_object_or_404(LegacyOffering, pk=pk)
        data = ExerciseInput(data=request.data)
        data.is_valid(raise_exception=True)
        exercise = data.save(
            offering_id=pk, user_id=access.user_id, removed=False, ghost=False
        )
        return Response(ExerciseInput(exercise).data, status=201)


class TeachingExerciseDetail(ExerciseView):
    @extend_schema(request=ExerciseInput, responses=ExerciseInput)
    def patch(self, request, pk):
        with transaction.atomic():
            exercise = get_object_or_404(
                LegacyExercise.objects.select_for_update(), pk=pk, removed=False
            )
            require_teacher(self.access(request, exercise.offering_id))
            if exercise.ghost:
                raise ValidationError("Edite o exercício original.")
            data = ExerciseInput(exercise, data=request.data, partial=True)
            data.is_valid(raise_exception=True)
            return Response(ExerciseInput(data.save()).data)

    @extend_schema(request=OfferingDeleteInput, responses={204: None})
    def delete(self, request, pk):
        exercise = get_object_or_404(LegacyExercise, pk=pk)
        require_teacher(self.access(request, exercise.offering_id))
        if exercise.ghost:
            raise ValidationError("Exclua o exercício original.")
        form = OfferingDeleteInput(data=request.data)
        form.is_valid(raise_exception=True)
        expected = f"E{pk}"
        if form.validated_data["confirmation"].strip().upper() != expected:
            raise ValidationError(
                {
                    "confirmation": (
                        f"Digite o código do exercício ({expected}) para confirmar "
                        "a exclusão."
                    )
                }
            )
        with transaction.atomic():
            exercise = get_object_or_404(
                LegacyExercise.objects.select_for_update(), pk=pk
            )
            deliveries = LegacySubmission.objects.filter(exercise=exercise).count()
            if deliveries:
                return Response(
                    {
                        "detail": (
                            f"Este exercício tem {deliveries} entrega(s) e não pode "
                            "ser excluído. Nada foi apagado. Arquive o exercício antes."
                        ),
                        "deliveries": deliveries,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            case_ids = list(
                LegacyExerciseCase.objects.filter(exercise=exercise).values_list(
                    "pk", flat=True
                )
            )
            LegacyCaseResult.objects.filter(exercise_case_id__in=case_ids).delete()
            LegacyExerciseCaseFile.objects.filter(
                exercise_case_id__in=case_ids
            ).delete()
            ExerciseCaseWeight.objects.filter(exercise_case_id__in=case_ids).delete()
            LegacyExerciseCase.objects.filter(pk__in=case_ids).delete()
            LegacyCompilationFile.objects.filter(exercise=exercise).delete()
            LegacyExerciseAllowedFile.objects.filter(exercise=exercise).delete()
            TeachingJob.objects.filter(exercise=exercise).delete()
            ReferenceRun.objects.filter(exercise=exercise).delete()
            ExerciseZipProfile.objects.filter(exercise=exercise).delete()
            ExercisePromptReview.objects.filter(exercise=exercise).delete()
            ExerciseSubmissionLimit.objects.filter(exercise=exercise).delete()
            ExerciseListItem.objects.filter(exercise=exercise).delete()
            exercise.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExerciseArchiveData(serializers.Serializer):
    archived = serializers.BooleanField()


class TeachingExerciseArchive(AcademicView):
    @extend_schema(request=ExerciseArchiveData, responses=ExerciseArchiveData)
    def post(self, request, pk):
        data = ExerciseArchiveData(data=request.data)
        data.is_valid(raise_exception=True)
        archived = data.validated_data["archived"]
        with transaction.atomic():
            exercise = get_object_or_404(
                LegacyExercise.objects.select_for_update(), pk=pk
            )
            require_teacher(self.access(request, exercise.offering_id))
            exercise.removed = archived
            exercise.save(update_fields=("removed",))
        return Response({"archived": archived})


class TeachingArchivedExercises(AcademicView):
    @extend_schema(responses=ExerciseData(many=True))
    def get(self, request, pk):
        require_teacher(self.access(request, pk))
        exercises = (
            LegacyExercise.objects.select_related("submission_limit")
            .filter(offering_id=pk, removed=True)
            .order_by("-deadline", "id")
        )
        return Response(ExerciseData(exercises, many=True).data)
