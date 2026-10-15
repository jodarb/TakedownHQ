"""periodic runs per asset: trigger-started or set on the asset (asset_tool_schedules)

Replaces the global per-tool periodicity (tool_configs.schedule_interval_hours) and the per-asset
switch (assets.periodic_disabled). Existing assets start without periodic runs.

Revision ID: 0024
Revises: 0023
Create Date: 2026-10-15 23:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

source = postgresql.ENUM("trigger", "asset", name="schedule_source", create_type=False)
stop = postgresql.ENUM("manual", "closure", "inactivity", name="schedule_stop", create_type=False)


def upgrade() -> None:
    source.create(op.get_bind(), checkfirst=True)
    stop.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "asset_tool_schedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("asset_id", sa.Uuid(), nullable=False),
        sa.Column("tool_key", sa.String(length=64), nullable=False),
        sa.Column("source", source, nullable=False),
        sa.Column("trigger", sa.String(length=32), nullable=True),
        sa.Column("interval_hours", sa.Integer(), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("allow_direct", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stopped_reason", stop, nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "tool_key", name="uq_asset_tool_schedule"),
    )
    op.create_index(
        "ix_asset_tool_schedules_asset_id", "asset_tool_schedules", ["asset_id"], unique=False
    )

    op.add_column("tool_configs", sa.Column("create_interval_hours", sa.Integer(), nullable=True))
    op.add_column(
        "tool_configs",
        sa.Column(
            "status_intervals",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    # La periodicidad global de una herramienta que también se disparaba al pasar a «Solicitado»
    # (¿Sigue en línea?) pasa a ese disparador; no se crean periódicas para los activos existentes.
    op.execute(
        """
        UPDATE tool_configs
        SET status_intervals = jsonb_build_object('requested', schedule_interval_hours)
        WHERE schedule_interval_hours IS NOT NULL AND trigger_statuses ? 'requested'
        """
    )
    op.drop_column("tool_configs", "schedule_interval_hours")
    op.drop_column("assets", "periodic_disabled")


def downgrade() -> None:
    op.add_column(
        "assets",
        sa.Column("periodic_disabled", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("tool_configs", sa.Column("schedule_interval_hours", sa.Integer(), nullable=True))
    op.drop_column("tool_configs", "status_intervals")
    op.drop_column("tool_configs", "create_interval_hours")
    op.drop_index("ix_asset_tool_schedules_asset_id", table_name="asset_tool_schedules")
    op.drop_table("asset_tool_schedules")
    stop.drop(op.get_bind(), checkfirst=True)
    source.drop(op.get_bind(), checkfirst=True)
