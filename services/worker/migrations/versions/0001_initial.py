"""initial schema

Creates all CLOSEOUT tables from the model metadata. The models are the single
source of truth; this migration materializes them for both SQLite and
PostgreSQL. Subsequent schema changes should be added as granular migrations.

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01
"""
from alembic import op

from app.db import Base
from app import models  # noqa: F401  register all tables

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
