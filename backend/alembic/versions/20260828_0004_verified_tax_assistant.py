"""Verified tax knowledge base and grounded assistant.

Revision ID: 20260828_0004
"""
from alembic import op

from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision="20260828_0004"
down_revision="20260828_0003"
branch_labels=None
depends_on=None

TABLES=["knowledge_sources","knowledge_documents","knowledge_chunks","knowledge_embeddings",
        "assistant_conversations","assistant_messages"]


def upgrade():
    bind=op.get_bind()
    for name in TABLES:Base.metadata.tables[name].create(bind=bind,checkfirst=True)


def downgrade():
    bind=op.get_bind()
    for name in reversed(TABLES):Base.metadata.tables[name].drop(bind=bind,checkfirst=True)
