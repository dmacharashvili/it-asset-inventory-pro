"""v1.1: session security, LDAP identity source, user location, unified movement log, purchase requests

- users: location, auth_source/ldap_dn, token_version, lockout fields, must_change_password
- stock_movements: also logs asset movements (asset_id, from/to user, location, status), edit + reversal
- asset_history: rows copied into stock_movements, then the table is dropped
- requests: purchase fields (title, estimated_cost, vendor, link)

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MOVEMENT_FKS = [  # (name, column, target table)
    ("fk_movements_asset", "asset_id", "assets"),
    ("fk_movements_from_user", "from_user_id", "users"),
    ("fk_movements_to_user", "to_user_id", "users"),
    ("fk_movements_from_location", "from_location_id", "locations"),
    ("fk_movements_to_location", "to_location_id", "locations"),
    ("fk_movements_reverses", "reverses_id", "stock_movements"),
    ("fk_movements_edited_by", "edited_by", "users"),
]


def upgrade() -> None:
    # ---- users
    op.add_column("users", sa.Column("location_id", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("auth_source", sa.String(10), nullable=False, server_default="local"))
    op.add_column("users", sa.Column("ldap_dn", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_foreign_key("fk_users_location", "users", "locations", ["location_id"], ["id"])

    # ---- requests (purchase)
    op.add_column("requests", sa.Column("title", sa.String(200), nullable=True))
    op.add_column("requests", sa.Column("estimated_cost", sa.Numeric(10, 2), nullable=True))
    op.add_column("requests", sa.Column("vendor", sa.String(200), nullable=True))
    op.add_column("requests", sa.Column("link", sa.String(500), nullable=True))

    # ---- stock_movements -> unified movement log
    for col in ("asset_id", "from_user_id", "to_user_id", "from_location_id", "to_location_id",
                "reverses_id", "edited_by"):
        op.add_column("stock_movements", sa.Column(col, sa.Integer(), nullable=True))
    op.add_column("stock_movements", sa.Column("from_status", sa.String(20), nullable=True))
    op.add_column("stock_movements", sa.Column("to_status", sa.String(20), nullable=True))
    op.add_column("stock_movements", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))
    for col in ("product_id", "previous_stock", "new_stock"):
        op.alter_column("stock_movements", col, existing_type=sa.Integer(), nullable=True)
    op.create_index("ix_stock_movements_asset_id", "stock_movements", ["asset_id"])
    for name, col, target in MOVEMENT_FKS:
        op.create_foreign_key(name, "stock_movements", target, [col], ["id"])

    # ---- copy old asset history into the movement log, then drop it
    op.execute("""
        INSERT INTO stock_movements (asset_id, movement_type, quantity, from_user_id, to_user_id,
                                     from_location_id, to_location_id, to_status, reason, performed_by, created_at)
        SELECT asset_id,
               CASE action WHEN 'created' THEN 'created' WHEN 'assigned' THEN 'assign'
                           WHEN 'returned' THEN 'return' WHEN 'moved' THEN 'transfer' ELSE 'status' END,
               1, from_user_id, to_user_id, from_location_id, to_location_id,
               CASE action WHEN 'repair' THEN 'in_repair' WHEN 'retired' THEN 'retired'
                           WHEN 'assigned' THEN 'assigned' WHEN 'returned' THEN 'in_stock' ELSE NULL END,
               note, performed_by, created_at
        FROM asset_history ORDER BY id
    """)
    op.drop_index("ix_asset_history_asset_id", table_name="asset_history")
    op.drop_table("asset_history")


def downgrade() -> None:
    op.create_table(
        "asset_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), sa.ForeignKey("assets.id"), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("from_user_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("to_user_id", sa.Integer(), sa.ForeignKey("users.id")),
        sa.Column("from_location_id", sa.Integer(), sa.ForeignKey("locations.id")),
        sa.Column("to_location_id", sa.Integer(), sa.ForeignKey("locations.id")),
        sa.Column("note", sa.String(255)),
        sa.Column("performed_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_asset_history_asset_id", "asset_history", ["asset_id"])
    op.execute("DELETE FROM stock_movements WHERE asset_id IS NOT NULL")
    for name, _col, _target in MOVEMENT_FKS:
        op.drop_constraint(name, "stock_movements", type_="foreignkey")
    op.drop_index("ix_stock_movements_asset_id", table_name="stock_movements")
    for col in ("product_id", "previous_stock", "new_stock"):
        op.alter_column("stock_movements", col, existing_type=sa.Integer(), nullable=False)
    for col in ("asset_id", "from_user_id", "to_user_id", "from_location_id", "to_location_id", "reverses_id",
                "edited_by", "from_status", "to_status", "edited_at"):
        op.drop_column("stock_movements", col)
    for col in ("title", "estimated_cost", "vendor", "link"):
        op.drop_column("requests", col)
    op.drop_constraint("fk_users_location", "users", type_="foreignkey")
    for col in ("location_id", "auth_source", "ldap_dn", "token_version", "failed_logins", "locked_until",
                "last_login_at", "password_changed_at", "must_change_password"):
        op.drop_column("users", col)
