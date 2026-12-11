"""Reader accounts: password hashes + sign-in sessions.

Until now ``users`` held the single seeded stub reader. Real readers sign up with an
email + password (``users.password_hash``, NULL for the stub/guest row, which can never
sign in) and each sign-in is a row in ``user_sessions`` holding only the SHA-256 of the
bearer token the client keeps. Per-reader state already keys on ``user_id``, so nothing
else changes.

Hand-written (mirrors 0001-0005). ``downgrade`` drops exactly what is added here.

Revision ID: 0006_user_accounts
Revises: 0005_ingest_run_counts
Create Date: 2026-12-11
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision = "0006_user_accounts"
down_revision = "0005_ingest_run_counts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(), nullable=True))
    op.create_table(
        "user_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_sessions_user_id", table_name="user_sessions")
    op.drop_table("user_sessions")
    op.drop_column("users", "password_hash")
