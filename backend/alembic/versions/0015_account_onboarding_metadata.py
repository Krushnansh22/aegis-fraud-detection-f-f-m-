"""Add account onboarding metadata used by new-account fraud and KYC risk views.

Revision ID: 0015_account_onboarding
Revises: 0014_continuous_ml
Create Date: 2026-12-30

Additive and reversible. Existing rows default to not-new and null KYC/age.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0015_account_onboarding"
down_revision: str | None = "0014_continuous_ml"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("accounts")}
    if "account_age_days" not in cols:
        op.add_column(
            "accounts",
            sa.Column("account_age_days", sa.Float(), nullable=True),
        )
    if "kyc_status" not in cols:
        op.add_column(
            "accounts",
            sa.Column("kyc_status", sa.String(length=32), nullable=True),
        )
    if "is_new_account" not in cols:
        op.add_column(
            "accounts",
            sa.Column(
                "is_new_account",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("accounts")}
    if "is_new_account" in cols:
        op.drop_column("accounts", "is_new_account")
    if "kyc_status" in cols:
        op.drop_column("accounts", "kyc_status")
    if "account_age_days" in cols:
        op.drop_column("accounts", "account_age_days")
