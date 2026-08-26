"""AIS, Form 26AS, normalized data and reconciliation.

Revision ID: 20260826_0002
"""
from alembic import op
from app.core.database import Base
from app.models import *  # noqa
revision="20260826_0002";down_revision="20260826_0001";branch_labels=None;depends_on=None
NEW_TABLES=["ais_extractions","ais_transactions","form26as_extractions","form26as_tds_entries","normalized_tax_items","reconciliation_runs","reconciliation_results"]
def upgrade():
    bind=op.get_bind()
    for name in NEW_TABLES: Base.metadata.tables[name].create(bind=bind,checkfirst=True)
def downgrade():
    bind=op.get_bind()
    for name in reversed(NEW_TABLES): Base.metadata.tables[name].drop(bind=bind,checkfirst=True)
