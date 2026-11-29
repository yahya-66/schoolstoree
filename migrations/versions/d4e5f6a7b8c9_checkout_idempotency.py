"""Add a unique checkout submission token to orders.

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-11-01
"""
from alembic import op
import sqlalchemy as sa


revision = 'd4e5f6a7b8c9'
down_revision = 'c3d4e5f6a7b8'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('orders') as batch_op:
        batch_op.add_column(sa.Column('checkout_token', sa.String(length=36), nullable=True))
        batch_op.create_index(
            'ix_orders_checkout_token',
            ['checkout_token'],
            unique=True,
        )


def downgrade():
    with op.batch_alter_table('orders') as batch_op:
        batch_op.drop_index('ix_orders_checkout_token')
        batch_op.drop_column('checkout_token')
