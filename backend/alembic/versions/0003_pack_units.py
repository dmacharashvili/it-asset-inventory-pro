"""v1.2: optional pack unit per product (e.g. 1 box = 10 pcs)

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("products", sa.Column("pack_unit", sa.String(20), nullable=True))
    op.add_column("products", sa.Column("pack_size", sa.Integer(), nullable=True))
    # v1.0 allowed free text: map unknown units to "pcs" so every product has a valid unit
    op.execute("UPDATE products SET unit = 'pcs' WHERE unit NOT IN "
               "('pcs','box','pack','set','pair','kit','roll','ream','m')")


def downgrade() -> None:
    op.drop_column("products", "pack_size")
    op.drop_column("products", "pack_unit")
