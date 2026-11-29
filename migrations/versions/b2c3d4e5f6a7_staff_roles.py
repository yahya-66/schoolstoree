"""Replace the admin flag with staff roles.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-10-29
"""
from alembic import op
import sqlalchemy as sa


revision = 'b2c3d4e5f6a7'
down_revision = 'a1b2c3d4e5f6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('role', sa.String(length=20), nullable=True))

    op.execute(
        "UPDATE users SET role = CASE WHEN is_admin = TRUE "
        "THEN 'admin' ELSE 'customer' END"
    )

    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column(
            'role',
            existing_type=sa.String(length=20),
            nullable=False,
            server_default='customer',
        )
        batch_op.drop_column('is_admin')


def downgrade():
    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(
            sa.Column('is_admin', sa.Boolean(), nullable=False, server_default=sa.false())
        )

    op.execute("UPDATE users SET is_admin = (role = 'admin')")

    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_column('role')
