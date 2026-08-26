"""Milestone 1 relational schema.

Revision ID: 20260826_0001
"""
from alembic import op

from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision = "20260826_0001"
down_revision = None
branch_labels = None
depends_on = None
ORIGINAL_TABLES = ["users", "refresh_tokens", "tax_profiles", "documents", "form16_extractions", "document_extracted_fields", "document_validation_results"]


def upgrade() -> None:
    # The metadata defines explicit FKs, indexes, uniques, JSON and DECIMAL types.
    bind = op.get_bind()
    for name in ORIGINAL_TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    for name in reversed(ORIGINAL_TABLES):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
