"""Model registry — importing this module registers all ORM tables."""
from __future__ import annotations

from app.models.analysis import (
    Blocker,
    FeatureClaim,
    FeatureEvidence,
    ProjectFamily,
    ProjectFamilyMember,
    ReadinessScore,
    Recommendation,
    ScoreComponent,
)
from app.models.build import (
    JobLog,
    Patch,
    ReleaseCandidate,
    SandboxJob,
    Task,
    TaskDependency,
    TestRun,
)
from app.models.intent import (
    Decision,
    DocumentChunk,
    ExtractedIntentItem,
    ImportedDocument,
)
from app.models.repo import (
    Artifact,
    Branch,
    BuildWorkflow,
    Commit,
    Issue,
    PullRequest,
    Release,
    Repository,
    RepositorySnapshot,
)
from app.models.source import SourceConnection, SourceSyncRun
from app.models.user import (
    AuditEvent,
    Credential,
    ModelProvider,
    ModelRoleAssignment,
    ModelRun,
    User,
)

__all__ = [
    "AuditEvent",
    "Artifact",
    "Blocker",
    "Branch",
    "BuildWorkflow",
    "Commit",
    "Credential",
    "Decision",
    "DocumentChunk",
    "ExtractedIntentItem",
    "FeatureClaim",
    "FeatureEvidence",
    "ImportedDocument",
    "Issue",
    "JobLog",
    "ModelProvider",
    "ModelRoleAssignment",
    "ModelRun",
    "Patch",
    "ProjectFamily",
    "ProjectFamilyMember",
    "PullRequest",
    "ReadinessScore",
    "Recommendation",
    "Release",
    "ReleaseCandidate",
    "Repository",
    "RepositorySnapshot",
    "SandboxJob",
    "ScoreComponent",
    "SourceConnection",
    "SourceSyncRun",
    "Task",
    "TaskDependency",
    "TestRun",
    "User",
]
