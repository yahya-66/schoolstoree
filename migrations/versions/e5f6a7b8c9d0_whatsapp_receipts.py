"""Add WhatsApp receipt delivery state to orders.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-11-15
"""
from alembic import op
import sqlalchemy as sa


revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('orders') as batch_op:
        batch_op.add_column(sa.Column('whatsapp_receipt_sent_at', sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column('whatsapp_receipt_claimed_at', sa.DateTime(), nullable=True))


def downgrade():
    with op.batch_alter_table('orders') as batch_op:
        batch_op.drop_column('whatsapp_receipt_claimed_at')
        batch_op.drop_column('whatsapp_receipt_sent_at')
