"""ITR form recommendations and internal filing drafts.

Revision ID: 20260830_0007
"""
from alembic import op
from app.core.database import Base
from app.models import *  # noqa: F401,F403

revision="20260830_0007"
down_revision="20260828_0006"
branch_labels=None
depends_on=None

TABLES=["itr_form_recommendations","itr_drafts","itr_draft_validation_results"]

def upgrade():
    bind=op.get_bind()
    if bind.dialect.name=="mysql":
        op.execute("ALTER TABLE knowledge_chunks MODIFY topic ENUM('FORM16','AIS','FORM26AS','TDS','SALARY','STANDARD_DEDUCTION','SECTION_80C','SECTION_80D','SECTION_80CCD','SECTION_80E','HOME_LOAN','LIFE_INSURANCE','HEALTH_INSURANCE','EDUCATION_LOAN','NPS','OLD_REGIME','NEW_REGIME','REBATE','CESS','SURCHARGE','ITR_FILING','CAPITAL_GAINS','REFUND','TAX_PAYABLE','RECONCILIATION','OTHER') NOT NULL")
    for name in TABLES:Base.metadata.tables[name].create(bind=bind,checkfirst=True)

def downgrade():
    bind=op.get_bind()
    for name in reversed(TABLES):Base.metadata.tables[name].drop(bind=bind,checkfirst=True)
