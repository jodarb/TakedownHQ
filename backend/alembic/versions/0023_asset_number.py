"""assets: visible incremental and immutable ID (number)

Revision ID: 0023
Revises: 0022
Create Date: 2026-10-15 22:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Los activos existentes se numeran por fecha de alta; después la columna pasa a ser una
    # identidad GENERATED ALWAYS que sigue a partir del último número.
    op.add_column("assets", sa.Column("number", sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE assets SET number = n.rn
        FROM (SELECT id, row_number() OVER (ORDER BY created_at, id) AS rn FROM assets) AS n
        WHERE assets.id = n.id
        """
    )
    start = op.get_bind().execute(sa.text("SELECT COALESCE(MAX(number), 0) + 1 FROM assets")).scalar()
    op.alter_column("assets", "number", nullable=False)
    op.execute(
        f"ALTER TABLE assets ALTER COLUMN number ADD GENERATED ALWAYS AS IDENTITY (START WITH {start})"
    )
    op.create_unique_constraint("uq_assets_number", "assets", ["number"])
    # Inmutable bajo cualquier concepto: ni la aplicación ni un UPDATE a mano pueden cambiarlo.
    op.execute(
        """
        CREATE FUNCTION assets_number_immutable() RETURNS trigger AS $$
        BEGIN
            IF NEW.number IS DISTINCT FROM OLD.number THEN
                RAISE EXCEPTION 'El ID de un activo (number) no se puede cambiar';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER assets_number_immutable BEFORE UPDATE OF number ON assets
        FOR EACH ROW EXECUTE FUNCTION assets_number_immutable()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER assets_number_immutable ON assets")
    op.execute("DROP FUNCTION assets_number_immutable()")
    op.drop_constraint("uq_assets_number", "assets", type_="unique")
    op.drop_column("assets", "number")
