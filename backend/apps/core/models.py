"""Read mappings for tables owned by the legacy schema."""

from uuid import uuid4

from django.db import models


class LegacyUser(models.Model):
    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=255, unique=True)
    name = models.CharField(max_length=255)
    password = models.CharField(max_length=40)
    type = models.IntegerField()
    creation = models.DateTimeField()
    confirmed = models.BooleanField(blank=True, null=True)
    university_id = models.IntegerField(blank=True, null=True)
    identifier = models.CharField(max_length=50, blank=True, null=True)
    source = models.IntegerField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "users"


class LegacyUniversity(models.Model):
    id = models.AutoField(primary_key=True)
    abbreviation = models.CharField(max_length=20)
    name = models.CharField(max_length=210)
    student_identifier_text = models.CharField(max_length=40, blank=True, null=True)
    type = models.IntegerField(blank=True, null=True)
    state = models.CharField(max_length=5, blank=True, null=True)

    class Meta:
        managed = False
        db_table = "universities"


class LegacyCourse(models.Model):
    id = models.AutoField(primary_key=True)
    code = models.CharField(max_length=16)
    title = models.CharField(max_length=255)
    university_id = models.IntegerField()

    class Meta:
        managed = False
        db_table = "courses"


class LegacyOffering(models.Model):
    id = models.AutoField(primary_key=True)
    course = models.ForeignKey(LegacyCourse, models.DO_NOTHING)
    year = models.IntegerField()
    term = models.IntegerField()
    classroom = models.CharField(max_length=45, blank=True, null=True)
    end_date = models.DateField()
    visible_to_enroll = models.BooleanField(blank=True, null=True)
    enrollment_code = models.CharField(max_length=10, blank=True, null=True)
    max_students = models.IntegerField(blank=True, null=True)
    max_exercises = models.IntegerField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "offerings"
        unique_together = (("course", "year", "term", "classroom"),)


class LegacyEnrollment(models.Model):
    id = models.AutoField(primary_key=True)
    offering = models.ForeignKey(LegacyOffering, models.DO_NOTHING)
    user = models.ForeignKey(LegacyUser, models.DO_NOTHING, db_column="user_id")
    role = models.IntegerField()
    banned = models.BooleanField(blank=True, null=True)

    @property
    def user_email_id(self) -> str:
        return self.user.email

    class Meta:
        managed = False
        db_table = "enrollments"
        unique_together = (("offering", "user"),)


class LegacyExercise(models.Model):
    id = models.AutoField(primary_key=True)
    offering = models.ForeignKey(LegacyOffering, models.DO_NOTHING)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True, null=True)
    deadline = models.DateTimeField()
    user = models.ForeignKey(
        LegacyUser, models.DO_NOTHING, db_column="user_id", blank=True, null=True
    )
    type = models.IntegerField()
    open_date = models.DateTimeField(blank=True, null=True)
    show_before_opening = models.BooleanField(blank=True, null=True)
    cases_change = models.DateTimeField(blank=True, null=True)
    removed = models.BooleanField(blank=True, null=True)
    ghost = models.BooleanField(blank=True, null=True)
    real_id = models.IntegerField(blank=True, null=True)
    public = models.BooleanField(blank=True, null=True)
    markdown = models.BooleanField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "exercises"


class LegacyExerciseCase(models.Model):
    id = models.AutoField(primary_key=True)
    exercise = models.ForeignKey(LegacyExercise, models.DO_NOTHING)
    input = models.TextField(blank=True, null=True)
    input_type = models.IntegerField()
    output = models.TextField(blank=True, null=True)
    output_type = models.IntegerField()
    show_input = models.BooleanField(blank=True, null=True)
    show_expected_output = models.BooleanField(blank=True, null=True)
    maxmemsize = models.IntegerField()
    cputime = models.IntegerField()
    stacksize = models.IntegerField()
    show_user_output = models.BooleanField(blank=True, null=True)
    file_size = models.IntegerField()
    abs_error = models.FloatField(blank=True, null=True)
    last_update = models.DateTimeField(blank=True, null=True)
    input_md5 = models.CharField(max_length=40, blank=True, null=True)
    output_md5 = models.CharField(max_length=40, blank=True, null=True)

    class Meta:
        managed = False
        db_table = "exercise_cases"


class LegacyExerciseCaseFile(models.Model):
    id = models.AutoField(primary_key=True)
    exercise_case = models.ForeignKey(LegacyExerciseCase, models.DO_NOTHING)
    path = models.CharField(max_length=150)
    created_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "exercise_case_files"


class LegacySubmission(models.Model):
    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(LegacyUser, models.DO_NOTHING, db_column="user_id")

    @property
    def user_email_id(self) -> str:
        return self.user.email
    exercise = models.ForeignKey(LegacyExercise, models.DO_NOTHING)
    commit_time = models.DateTimeField()
    status = models.IntegerField()
    hash = models.CharField(max_length=150, blank=True, null=True)
    corrects = models.IntegerField(blank=True, null=True)
    score = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    compiled = models.BooleanField(blank=True, null=True)
    compiled_message = models.TextField(blank=True, null=True)
    compilation_started = models.DateTimeField(blank=True, null=True)
    compilation_finished = models.DateTimeField(blank=True, null=True)
    compiled_signal = models.CharField(max_length=50, blank=True, null=True)
    compiled_error = models.TextField(blank=True, null=True)
    ip = models.CharField(max_length=30, blank=True, null=True)
    aws_key = models.CharField(max_length=150, blank=True, null=True)

    class Meta:
        managed = False
        db_table = "commits"


class LegacyCaseResult(models.Model):
    id = models.AutoField(primary_key=True)
    commit = models.ForeignKey(LegacySubmission, models.DO_NOTHING)
    exercise_case = models.ForeignKey(LegacyExerciseCase, models.DO_NOTHING)
    cputime = models.DecimalField(max_digits=15, decimal_places=4)
    memused = models.IntegerField()
    output = models.TextField()
    output_type = models.IntegerField()
    status = models.IntegerField()
    status_message = models.TextField(blank=True, null=True)
    error = models.TextField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "commits_exercise_cases"


class LegacyCompilationFile(models.Model):
    id = models.AutoField(primary_key=True)
    exercise = models.ForeignKey(LegacyExercise, models.DO_NOTHING)
    path = models.CharField(max_length=150)

    class Meta:
        managed = False
        db_table = "compilation_files"


class LegacyAllowedFile(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=200)
    extension = models.CharField(max_length=20)
    compilable = models.BooleanField(blank=True, null=True)
    compile_command = models.CharField(max_length=255, blank=True, null=True)
    run_command = models.CharField(max_length=255, blank=True, null=True)
    available = models.BooleanField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "allowed_files"


class LegacyExerciseAllowedFile(models.Model):
    id = models.AutoField(primary_key=True)
    exercise = models.ForeignKey(LegacyExercise, models.DO_NOTHING)
    allowed_file = models.ForeignKey(
        LegacyAllowedFile, models.DO_NOTHING, blank=True, null=True
    )

    class Meta:
        managed = False
        db_table = "allowed_files_exercises"


class LegacyLog(models.Model):
    """Auditoria legada (`logs`); gravada pelo PHP, somente leitura aqui."""

    id = models.AutoField(primary_key=True)
    user_email = models.CharField(max_length=255)
    datetime = models.DateTimeField()
    ip = models.CharField(max_length=15)
    action = models.TextField()

    class Meta:
        managed = False
        db_table = "logs"


class LegacyMailLog(models.Model):
    """Histórico de e-mails (`mail_logs`); não guarda credenciais na API."""

    id = models.AutoField(primary_key=True)
    sent_to = models.CharField(max_length=150, blank=True, null=True)
    subject = models.CharField(max_length=200, blank=True, null=True)
    message = models.TextField(blank=True, null=True)
    hash = models.CharField(max_length=80, blank=True, null=True)
    opened = models.IntegerField(blank=True, null=True)
    sent_date = models.DateTimeField(blank=True, null=True)
    first_opened_time = models.DateTimeField(blank=True, null=True)

    class Meta:
        managed = False
        db_table = "mail_logs"


class TeachingJob(models.Model):
    class Kind(models.TextChoices):
        REGRADE = "regrade"
        EXPORT = "export"
        IMPORT = "import"

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    exercise = models.ForeignKey(LegacyExercise, models.CASCADE)
    requested_by = models.EmailField()
    kind = models.CharField(max_length=8, choices=Kind.choices)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.QUEUED
    )
    through_submission_id = models.PositiveIntegerField()
    total = models.PositiveIntegerField(default=0)
    processed = models.PositiveIntegerField(default=0)
    skipped = models.PositiveIntegerField(default=0)
    work_ids = models.JSONField(null=True)
    skipped_submissions = models.JSONField(default=list)
    item_errors = models.JSONField(default=list, blank=True)
    source_key = models.CharField(max_length=512, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    retry_job = models.ForeignKey("self", models.SET_NULL, null=True, related_name="+")
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("exercise", "kind"),
                condition=models.Q(status="queued"),
                name="one_queued_job_per_exercise_kind",
            ),
        )
        indexes = (models.Index(fields=("status", "id")),)


class ExerciseZipProfile(models.Model):
    """How a ZIP project submission is built; a row enables ZIP for the exercise."""

    class Language(models.TextChoices):
        C = "c", "C"
        CPP = "cpp", "C++"
        PYTHON = "py", "Python"
        MAKE = "make", "Makefile"
        AUTO = "auto", "Detectar linguagem"

    exercise = models.OneToOneField(LegacyExercise, models.CASCADE, primary_key=True)
    language = models.CharField(max_length=8, choices=Language.choices)
    entry_point = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "exercise_zip_profiles"


class ReferenceRun(models.Model):
    """A reference solution executed on its own queue, separate from submissions.

    The Django web process stores the uploaded file and creates a queued row.
    The engine's reference worker compiles and runs it against the exercise's
    cases and publishes the comparison here; no row of ``commits`` is written,
    so the official gradebook is untouched.
    """

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        CANCELLED = "cancelled"

    exercise = models.ForeignKey(LegacyExercise, models.CASCADE)
    requested_by = models.EmailField()
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.QUEUED
    )
    filename = models.CharField(max_length=255)
    storage_key = models.CharField(max_length=512)
    language = models.CharField(max_length=16, blank=True)
    entry_point = models.CharField(max_length=255, blank=True)
    total_cases = models.PositiveIntegerField(default=0)
    checked_cases = models.PositiveIntegerField(default=0)
    correct_cases = models.PositiveIntegerField(default=0)
    score = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True)
    expected_score = models.DecimalField(max_digits=10, decimal_places=2, default=10)
    issues = models.JSONField(default=list, blank=True)
    results = models.JSONField(default=list, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveIntegerField(default=0)
    cancel_requested = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "reference_runs"
        constraints = (
            models.UniqueConstraint(
                fields=("exercise",),
                condition=models.Q(status__in=("queued", "running")),
                name="one_active_reference_run_per_exercise",
            ),
        )
        indexes = (models.Index(fields=("status", "id")),)


class GradingExecution(models.Model):
    """How an official correction was executed; one row per publication."""

    submission = models.ForeignKey(
        LegacySubmission, models.CASCADE, db_column="submission_id"
    )
    executor = models.CharField(max_length=16)
    runtime = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "grading_executions"
        indexes = (models.Index(fields=("submission", "-created_at")),)


class SubmissionComment(models.Model):
    """Feedback written by the teaching team on a submission."""

    submission = models.ForeignKey(
        LegacySubmission, models.CASCADE, db_column="submission_id"
    )
    author_email = models.EmailField()
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "submission_comments"
        indexes = (models.Index(fields=("submission", "created_at")),)


class ExerciseList(models.Model):
    """Plano de uma lista de exercícios com abertura e prazo comuns.

    O legado guarda abertura e prazo em cada linha de ``exercises``. A lista
    mantém o rascunho por turma e, ao ser publicada, copia as suas datas para
    os exercícios participantes numa única transação.
    """

    class State(models.TextChoices):
        DRAFT = "draft", "Rascunho"
        PUBLISHED = "published", "Publicada"

    offering = models.ForeignKey(
        LegacyOffering, models.CASCADE, related_name="exercise_lists"
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    open_date = models.DateTimeField()
    deadline = models.DateTimeField()
    state = models.CharField(max_length=9, choices=State.choices, default=State.DRAFT)
    # Incrementada em cada alteração; o cliente envia a versão que leu para
    # recusar uma gravação sobre uma edição concorrente.
    revision = models.PositiveIntegerField(default=1)
    created_by = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "exercise_lists"
        indexes = (models.Index(fields=("offering", "state")),)
        constraints = (
            models.CheckConstraint(
                condition=models.Q(deadline__gt=models.F("open_date")),
                name="exercise_list_deadline_after_opening",
            ),
        )


class ExerciseListItem(models.Model):
    """Exercício participante de uma lista, na ordem definida pelo professor."""

    exercise_list = models.ForeignKey(
        ExerciseList, models.CASCADE, related_name="items"
    )
    exercise = models.ForeignKey(
        LegacyExercise, models.CASCADE, related_name="list_items"
    )
    position = models.PositiveIntegerField()

    class Meta:
        db_table = "exercise_list_items"
        ordering = ("position", "id")
        constraints = (
            # Uma lista é a única dona das datas do exercício: permitir o
            # mesmo exercício em duas listas faria a segunda publicação
            # sobrescrever o prazo combinado na primeira.
            models.UniqueConstraint(
                fields=("exercise",), name="exercise_list_unique_exercise"
            ),
            models.UniqueConstraint(
                fields=("exercise_list", "position"),
                name="exercise_list_unique_position",
                deferrable=models.Deferrable.DEFERRED,
            ),
            models.CheckConstraint(
                condition=models.Q(position__gte=1),
                name="exercise_list_item_position_positive",
            ),
        )


class OfferingMail(models.Model):
    """Outbox for messages to a class.

    The row is created before any delivery attempt. ``pending`` means no
    delivery backend was configured (the message was not sent); ``sent`` means
    every recipient accepted the message; ``failed`` records the delivery error
    and is never presented as a successful send.
    """

    class Status(models.TextChoices):
        PENDING = "pending"
        SENT = "sent"
        FAILED = "failed"

    offering = models.ForeignKey(LegacyOffering, models.CASCADE, related_name="+")
    requested_by = models.EmailField()
    subject = models.CharField(max_length=255)
    message = models.TextField()
    recipients = models.JSONField(default=list)
    status = models.CharField(
        max_length=7, choices=Status.choices, default=Status.PENDING
    )
    delivery_backend = models.CharField(max_length=16, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = "offering_mail_outbox"
        indexes = (models.Index(fields=("offering", "-created_at")),)


class LegacyQuestion(models.Model):
    """FAQ entry owned by the legacy ``questions`` table."""

    id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=350, blank=True, null=True)
    text = models.TextField(blank=True, null=True)
    tags = models.CharField(max_length=350, blank=True, null=True)

    class Meta:
        managed = False
        db_table = "questions"


class LegacyTicket(models.Model):
    """Support ticket owned by the legacy ``tickets`` table.

    The legacy schema has a single ``message`` column and no reply thread, so an
    administrator reply updates the stored message.
    """

    id = models.AutoField(primary_key=True)
    user = models.ForeignKey(LegacyUser, models.DO_NOTHING, db_column="user_id")
    datetime = models.DateTimeField()
    type = models.IntegerField()
    status = models.IntegerField()
    solved = models.BooleanField(blank=True, null=True)
    priority = models.IntegerField()
    message = models.TextField()

    @property
    def users_email_id(self) -> str:
        return self.user.email

    class Meta:
        managed = False
        db_table = "tickets"


class LegacyAlert(models.Model):
    """Notice owned by the legacy ``alerts`` table."""

    id = models.AutoField(primary_key=True)
    type = models.IntegerField()
    offering = models.ForeignKey(
        LegacyOffering, models.DO_NOTHING, blank=True, null=True
    )
    recipients = models.IntegerField()
    user = models.ForeignKey(LegacyUser, models.DO_NOTHING, db_column="user_id")
    valid = models.DateField()
    title = models.CharField(max_length=100)
    message = models.CharField(max_length=255)

    @property
    def user_email_id(self) -> str:
        return self.user.email

    class Meta:
        managed = False
        db_table = "alerts"


class ExercisePromptReview(models.Model):
    exercise = models.OneToOneField(LegacyExercise, models.CASCADE, primary_key=True)
    settings = models.JSONField()


class ExerciseSubmissionLimit(models.Model):
    """Limite opcional de submissões por aluno em um exercício."""

    exercise = models.OneToOneField(
        LegacyExercise,
        models.CASCADE,
        primary_key=True,
        related_name="submission_limit",
    )
    max_submissions = models.PositiveIntegerField()

    class Meta:
        db_table = "exercise_submission_limits"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(max_submissions__gte=1),
                name="exercise_submission_limit_positive",
            ),
        )


class ExerciseCaseWeight(models.Model):
    """Peso configurável para casos de teste manuais (0 a 100; padrão 1)."""

    exercise_case = models.OneToOneField(
        LegacyExerciseCase,
        models.CASCADE,
        primary_key=True,
        related_name="case_weight",
    )
    weight = models.PositiveIntegerField()

    class Meta:
        db_table = "exercise_case_weights"
        constraints = (
            models.CheckConstraint(
                condition=models.Q(weight__gte=0, weight__lte=100),
                name="exercise_case_weight_range",
            ),
        )


class ApiToken(models.Model):
    """Token pessoal revogável e com escopo para CLI e MCP."""

    user = models.ForeignKey(LegacyUser, models.CASCADE, db_column="user_id")
    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=16, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @property
    def user_email(self) -> str:
        return self.user.email

    class Meta:
        db_table = "api_tokens"
        indexes = (
            models.Index(
                fields=("user", "revoked_at"), name="api_tokens_user_id_rev_idx"
            ),
        )


class CliAuthCode(models.Model):
    """Código de autorização de uso único (PKCE S256) para login da CLI pelo navegador."""

    code_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(LegacyUser, models.CASCADE, db_column="user_id")
    label = models.CharField(max_length=120, default="CLI")
    scopes = models.JSONField(default=list)
    code_challenge = models.CharField(max_length=128)
    redirect_uri = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    @property
    def user_email(self) -> str:
        return self.user.email

    class Meta:
        db_table = "cli_auth_codes"


class ActionPlan(models.Model):
    """Plano de publicação/impacto preparado via CLI/MCP para aprovação explícita na web."""

    class Kind(models.TextChoices):
        PUBLISH_LIST = "publish_list", "Publicar lista"
        UPDATE_DEADLINE = "update_deadline", "Alterar prazo"
        BULK_REGRADE = "bulk_regrade", "Recorreção em lote"

    class Status(models.TextChoices):
        PENDING = "pending", "Pendente"
        EXECUTED = "executed", "Executado"
        EXPIRED = "expired", "Expirado"
        INVALIDATED = "invalidated", "Invalidado"

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    kind = models.CharField(max_length=24, choices=Kind.choices)
    offering = models.ForeignKey(LegacyOffering, models.DO_NOTHING)
    target_id = models.PositiveIntegerField()
    payload = models.JSONField(default=dict)
    summary = models.JSONField(default=dict)
    expected_revision = models.PositiveIntegerField(null=True, blank=True)
    created_by = models.EmailField()
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    approved_by = models.EmailField(blank=True, default="")
    executed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING
    )

    class Meta:
        db_table = "action_plans"
        indexes = (models.Index(fields=("offering", "status", "-created_at")),)


class SmtpSettings(models.Model):
    """Configuração de SMTP gerenciada pelo painel de administração (singleton id=1)."""

    enabled = models.BooleanField(default=True)
    host = models.CharField(max_length=255, blank=True, default="")
    port = models.PositiveIntegerField(default=587)
    username = models.CharField(max_length=255, blank=True, default="")
    password_encrypted = models.TextField(blank=True, default="")
    use_tls = models.BooleanField(default=True)
    use_ssl = models.BooleanField(default=False)
    from_email = models.CharField(max_length=255, blank=True, default="")
    timeout = models.PositiveIntegerField(default=15)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.EmailField(blank=True, default="")

    class Meta:
        db_table = "smtp_settings"


class CompilerImageBuild(models.Model):
    """Estado e progresso da compilação local de uma imagem do motor."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Na fila"
        BUILDING = "building", "Compilando"
        READY = "ready", "Pronta"
        FAILED = "failed", "Falhou"

    slug = models.CharField(max_length=64, unique=True)
    version = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED
    )
    progress = models.PositiveSmallIntegerField(default=0)
    stage = models.CharField(max_length=255, blank=True, default="")
    error = models.TextField(blank=True, default="")
    requested_by = models.EmailField(blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "compiler_image_builds"


class CompilerVersionCatalog(models.Model):
    """Cache persistente das versões mais recentes descobertas por linguagem."""

    slug = models.CharField(max_length=64, unique=True)
    versions = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "compiler_version_catalog"
