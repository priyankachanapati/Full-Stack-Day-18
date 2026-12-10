"""Day 18: llm_usage (one row per model call: tokens, latency, estimated cost)

On PostgreSQL the read-only dashboard role (created by deploy/postgres/init-grafana-reader.sh when
the database
volume is first created) may read this table and nothing else.

Revision ID: e8f4a2b6c7d1
Revises: d7e3f1a2b4c5
"""

import sqlalchemy as sa
from alembic import op

revision = "e8f4a2b6c7d1"
down_revision = "d7e3f1a2b4c5"
branch_labels = None
depends_on = None

GRANT = """
DO $$
BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'grafana_reader') THEN
    GRANT SELECT ON llm_usage TO grafana_reader;
  END IF;
END
$$;
"""


def upgrade() -> None:
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("operation", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("input_tokens", sa.Integer, nullable=False),
        sa.Column("output_tokens", sa.Integer, nullable=False),
        sa.Column("latency_ms", sa.Integer, nullable=False),
        sa.Column("estimated_cost_usd", sa.Float, nullable=False),
        sa.Column("request_id", sa.String(64)),
        sa.Column("trace_id", sa.String(32)),
    )
    op.create_index("ix_llm_usage_created_at", "llm_usage", ["created_at"])
    if op.get_bind().dialect.name == "postgresql":
        op.execute(GRANT)


def downgrade() -> None:
    op.drop_index("ix_llm_usage_created_at", table_name="llm_usage")
    op.drop_table("llm_usage")
