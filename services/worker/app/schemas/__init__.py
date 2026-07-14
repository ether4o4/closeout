"""Pydantic API contracts (request/response models).

These are the strictly-typed shared contracts; the frontend generates matching
TypeScript from the OpenAPI schema exposed at /openapi.json.
"""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

ORM = ConfigDict(from_attributes=True)


# ---- auth ----
class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=256)
    display_name: str | None = None


class LoginRequest(BaseModel):
    username: str
    password: str


class UnlockRequest(BaseModel):
    password: str


class UserOut(BaseModel):
    model_config = ORM
    id: int
    username: str
    display_name: str | None = None
    is_owner: bool = True


class AuthStatus(BaseModel):
    authenticated: bool
    owner_exists: bool
    vault_unlocked: bool = False
    user: UserOut | None = None


# ---- sources ----
class CreateConnectionRequest(BaseModel):
    kind: str
    name: str
    token: str | None = None  # PAT / provider key (stored encrypted)
    path: str | None = None  # local git folder
    read_only: bool = True
    config: dict = Field(default_factory=dict)


class ConnectionOut(BaseModel):
    model_config = ORM
    id: int
    kind: str
    name: str
    status: str
    read_only: bool
    is_demo: bool
    last_synced_at: dt.datetime | None = None


class SyncRunOut(BaseModel):
    model_config = ORM
    id: int
    status: str
    stage: str | None = None
    progress: int
    stages: list = Field(default_factory=list)
    repositories_found: int = 0
    error: str | None = None


# ---- repositories ----
class RepoSummary(BaseModel):
    model_config = ORM
    id: int
    name: str
    full_name: str | None = None
    family_id: int | None = None
    visibility: str
    primary_language: str | None = None
    frameworks: list = Field(default_factory=list)
    platforms: list = Field(default_factory=list)
    stage: str
    build_status: str
    test_status: str
    release_status: str
    doc_quality: str | None = None
    ship_score: float | None = None
    disposition: str | None = None
    last_commit_at: dt.datetime | None = None
    is_demo: bool = False
    loc: int = 0


class DispositionRequest(BaseModel):
    disposition: str
    lock: bool = False


# ---- decisions / intent ----
class IntentItemOut(BaseModel):
    model_config = ORM
    id: int
    category: str
    statement: str
    status: str
    project_hint: str | None = None
    confidence: str | None = None
    reviewed: bool
    signals: list = Field(default_factory=list)


class ConfirmIntentRequest(BaseModel):
    status: str  # approved/rejected/proposed/superseded/uncertain
    repository_id: int | None = None
    family_id: int | None = None
    reasoning: str | None = None


class DecisionOut(BaseModel):
    model_config = ORM
    id: int
    statement: str
    status: str
    source: str | None = None
    reasoning: str | None = None
    repository_id: int | None = None
    family_id: int | None = None
    implemented: bool
    decided_on: dt.datetime | None = None


class DecisionRequest(BaseModel):
    statement: str
    status: str = "approved"
    reasoning: str | None = None
    repository_id: int | None = None
    family_id: int | None = None
    alternatives: list = Field(default_factory=list)


# ---- build room ----
class CreateJobRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    repository_id: int | None = None
    branch: str | None = None
    mode: str = "analyze"
    objective: str | None = None
    command: str | None = None
    network_enabled: bool = False
    model_role: str | None = None
    context: dict = Field(default_factory=dict)


class JobOut(BaseModel):
    model_config = ORM
    id: int
    repository_id: int | None = None
    mode: str
    status: str
    objective: str | None = None
    command: str | None = None
    approved: bool
    exit_code: int | None = None
    changed_files: list = Field(default_factory=list)
    security_findings: list = Field(default_factory=list)
    result: dict | None = None
    error: str | None = None


# ---- prompt forge ----
class PromptForgeRequest(BaseModel):
    repository_id: int | None = None
    family_id: int | None = None
    task_id: int | None = None
    objective: str | None = None
    target: str = "claude_code"


# ---- providers ----
class ProviderRequest(BaseModel):
    kind: str
    name: str
    base_url: str | None = None
    default_model: str | None = None
    api_key: str | None = None
    config: dict = Field(default_factory=dict)


class RoleAssignmentRequest(BaseModel):
    role: str
    provider_id: int | None = None
    model: str | None = None


# ---- releases ----
class ReleaseCandidateRequest(BaseModel):
    repository_id: int
    version: str = "0.1.0"
    targets: list[str] = Field(default_factory=list)


class WeightsRequest(BaseModel):
    weights: dict[str, float]
