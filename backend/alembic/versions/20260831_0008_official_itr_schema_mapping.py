"""Official ITR schema registry, mapping, provenance and validation.

Revision ID: 20260831_0008
"""
from alembic import op
from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision="20260831_0008"
down_revision="20260830_0007"
branch_labels=None
depends_on=None

TABLES=["itr_schema_sources","itr_schema_artifacts","itr_schema_mapped_drafts","itr_field_mappings","itr_schema_validation_results","itr_schema_mapping_issues"]

def upgrade():
    bind=op.get_bind()
    for name in TABLES:Base.metadata.tables[name].create(bind=bind,checkfirst=True)

def downgrade():
    bind=op.get_bind()
    for name in reversed(TABLES):Base.metadata.tables[name].drop(bind=bind,checkfirst=True)
