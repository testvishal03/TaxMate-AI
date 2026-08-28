"""Extend normalized-item MySQL enums for capital gains without rewriting data.

Revision ID: 20260828_0006
"""
from alembic import op

revision="20260828_0006"
down_revision="20260828_0005"
branch_labels=None
depends_on=None


def upgrade():
    if op.get_bind().dialect.name=="mysql":
        op.execute("ALTER TABLE normalized_tax_items MODIFY item_type ENUM('SALARY','TDS','BANK_INTEREST','DEPOSIT_INTEREST','DIVIDEND','SECURITIES_TRANSACTION','MUTUAL_FUND_TRANSACTION','HOUSE_PROPERTY_RELATED','CAPITAL_GAIN_RELATED','CAPITAL_GAIN','CAPITAL_LOSS','OTHER_INCOME','TAX_PAYMENT','UNKNOWN') NOT NULL")
        op.execute("ALTER TABLE normalized_tax_items MODIFY amount_semantic ENUM('INCOME','GROSS_TRANSACTION_VALUE','TAX_DEDUCTED','TAX_DEPOSITED','INTEREST','DIVIDEND','SALARY','TAXABLE_GAIN','CAPITAL_LOSS','UNKNOWN') NOT NULL")


def downgrade():
    # Intentionally retain the enum values: narrowing a native MySQL ENUM can destroy
    # normalized capital-gain rows. Application/table downgrade remains safe.
    pass
