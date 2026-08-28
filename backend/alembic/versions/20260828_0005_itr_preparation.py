"""Conversational ITR preparation, corrections, and capital gains.

Revision ID: 20260828_0005
"""
from alembic import op
import sqlalchemy as sa

from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision = "20260828_0005"
down_revision = "20260828_0004"
branch_labels = None
depends_on = None

TABLES = [
    "canonical_tax_values",
    "tax_value_corrections",
    "preparation_sessions",
    "preparation_requirements",
    "preparation_answers",
    "capital_gains_extractions",
    "capital_gains_items",
    "tax_data_audit_events",
]


def upgrade():
    op.add_column("reconciliation_runs", sa.Column("canonical_data_fingerprint", sa.String(64), nullable=True))
    op.add_column("reconciliation_runs", sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_reconciliation_runs_canonical_data_fingerprint", "reconciliation_runs", ["canonical_data_fingerprint"])
    op.create_index("ix_reconciliation_runs_is_stale", "reconciliation_runs", ["is_stale"])
    op.add_column("tax_calculation_runs", sa.Column("canonical_data_fingerprint", sa.String(64), nullable=True))
    op.add_column("tax_calculation_runs", sa.Column("is_stale", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_tax_calculation_runs_canonical_data_fingerprint", "tax_calculation_runs", ["canonical_data_fingerprint"])
    op.create_index("ix_tax_calculation_runs_is_stale", "tax_calculation_runs", ["is_stale"])

    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=True)


def downgrade():
    bind = op.get_bind()
    for name in reversed(TABLES):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
    op.drop_index("ix_tax_calculation_runs_is_stale", table_name="tax_calculation_runs")
    op.drop_index("ix_tax_calculation_runs_canonical_data_fingerprint", table_name="tax_calculation_runs")
    op.drop_column("tax_calculation_runs", "is_stale")
    op.drop_column("tax_calculation_runs", "canonical_data_fingerprint")
    op.drop_index("ix_reconciliation_runs_is_stale", table_name="reconciliation_runs")
    op.drop_index("ix_reconciliation_runs_canonical_data_fingerprint", table_name="reconciliation_runs")
    op.drop_column("reconciliation_runs", "is_stale")
    op.drop_column("reconciliation_runs", "canonical_data_fingerprint")
