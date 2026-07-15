"""Controlled vocabularies used across the data model.

Stored as plain strings for cross-database portability; these classes document
the accepted values and are used by the engines and API schemas.
"""
from __future__ import annotations


class SourceKind:
    GITHUB_APP = "github_app"
    GITHUB_PAT = "github_pat"
    LOCAL_GIT = "local_git"
    ZIP_UPLOAD = "zip_upload"
    CHATGPT_EXPORT = "chatgpt_export"
    DOCUMENTS = "documents"
    GOOGLE_DRIVE = "google_drive"
    GMAIL = "gmail"
    CALENDAR = "calendar"
    PROJECT_NOTES = "project_notes"
    DEMO = "demo"


class Stage:
    """Lifecycle stage of a project/repository, coarse to fine."""

    IDEA = "idea"  # concept / docs only
    PROTOTYPE = "prototype"  # runs partially, incomplete
    ALPHA = "alpha"  # core workflow present, rough
    BETA = "beta"  # mostly works, needs polish/hardening
    RELEASABLE = "releasable"  # credible release possible now
    RELEASED = "released"  # has a real release artifact
    ARCHIVED = "archived"

    ALL = [IDEA, PROTOTYPE, ALPHA, BETA, RELEASABLE, RELEASED, ARCHIVED]


class Disposition:
    FINISH_NOW = "finish_now"
    CONTINUE_LATER = "continue_later"
    MERGE_INTO = "merge_into"
    EXTRACT_SHARED = "extract_shared"
    PRESERVE_REFERENCE = "preserve_reference"
    ARCHIVE = "archive"
    DELETE = "delete"

    ALL = [
        FINISH_NOW,
        CONTINUE_LATER,
        MERGE_INTO,
        EXTRACT_SHARED,
        PRESERVE_REFERENCE,
        ARCHIVE,
        DELETE,
    ]


class BuildStatus:
    UNKNOWN = "unknown"
    PASSING = "passing"
    FAILING = "failing"
    NO_BUILD = "no_build"


class TestStatus:
    UNKNOWN = "unknown"
    PASSING = "passing"
    FAILING = "failing"
    NONE = "none"


class ClaimStatus:
    """Claim-vs-reality classification."""

    VERIFIED = "verified"
    PLAUSIBLE_UNVERIFIED = "plausible_unverified"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"


class FeatureTruth:
    VERIFIED_WORKING = "verified_working"
    PRESENT_UNVERIFIED = "present_unverified"
    PARTIAL = "partially_implemented"
    INTERFACE_ONLY = "interface_only"
    DOCS_ONLY = "documentation_only"
    MISSING = "missing"
    SUPERSEDED = "superseded_elsewhere"


class BlockerKind:
    BUILD = "build"
    RUNTIME = "runtime"
    PRODUCT = "product"
    SECURITY = "security"
    DOCUMENTATION = "documentation"
    DISTRIBUTION = "distribution"
    ARCHITECTURE = "architecture"
    CREDENTIAL = "credential"


class Severity:
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class DecisionStatus:
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    UNCERTAIN = "uncertain"

    ALL = [PROPOSED, APPROVED, REJECTED, SUPERSEDED, UNCERTAIN]


class Confidence:
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class JobMode:
    ANALYZE = "analyze"
    PREPARE_PATCH = "prepare_patch"
    COMMIT = "commit"
    PUSH = "push"
    OPEN_PR = "open_pr"
    BUILD_RC = "build_rc"

    WRITE_MODES = [COMMIT, PUSH, OPEN_PR, BUILD_RC]
    ALL = [ANALYZE, PREPARE_PATCH, COMMIT, PUSH, OPEN_PR, BUILD_RC]


class JobStatus:
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_APPROVAL = "awaiting_approval"


class ModelRole:
    PORTFOLIO_CLASSIFIER = "portfolio_classifier"
    INTENT_RECONSTRUCTOR = "intent_reconstructor"
    CODE_ANALYST = "code_analyst"
    PRODUCT_REVIEWER = "product_reviewer"
    TASK_PLANNER = "task_planner"
    PATCH_GENERATOR = "patch_generator"
    VERIFICATION_REVIEWER = "verification_reviewer"
    RECOMMENDATION_SYNTHESIZER = "recommendation_synthesizer"
    EMBEDDING = "embedding"

    ALL = [
        PORTFOLIO_CLASSIFIER,
        INTENT_RECONSTRUCTOR,
        CODE_ANALYST,
        PRODUCT_REVIEWER,
        TASK_PLANNER,
        PATCH_GENERATOR,
        VERIFICATION_REVIEWER,
        RECOMMENDATION_SYNTHESIZER,
        EMBEDDING,
    ]


class ProviderKind:
    OPENAI = "openai"  # OpenAI-compatible
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"
    CUSTOM = "custom"
    LOCAL_EMBEDDING = "local_embedding"

    ALL = [OPENAI, ANTHROPIC, GEMINI, OPENROUTER, OLLAMA, CUSTOM, LOCAL_EMBEDDING]


class ReleaseTarget:
    WEB = "web"
    DOCKER = "docker"
    ANDROID_APK = "android_apk"
    WINDOWS = "windows"
    PYTHON_PKG = "python_package"
    NODE_PKG = "node_package"
    ZIP = "zip"
    GITHUB_RELEASE = "github_release"


class EvidenceKind:
    """Source of a statement: programmatic evidence vs model inference."""

    PROGRAMMATIC = "programmatic"
    MODEL_INFERENCE = "model_inference"
    USER_CONFIRMED = "user_confirmed"
    DOCUMENTATION = "documentation"
