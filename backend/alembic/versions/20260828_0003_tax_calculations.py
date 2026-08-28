"""Deterministic tax calculations and regime comparisons.

Revision ID: 20260828_0003
"""
from alembic import op

from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision = "20260828_0003"
down_revision = "20260826_0002"
branch_labels = None
depends_on = None

TABLES = ["tax_calculation_runs", "tax_regime_comparisons"]


def upgrade():
    bind = op.get_bind()
    for name in TABLES:
        Base.metadata.tables[name].create(bind=bind, checkfirst=True)


def downgrade():
    bind = op.get_bind()
    for name in reversed(TABLES):
        Base.metadata.tables[name].drop(bind=bind, checkfirst=True)
