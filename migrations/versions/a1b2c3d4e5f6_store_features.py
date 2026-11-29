"""Add payment, fulfillment, order tracking, and reviews.

Revision ID: a1b2c3d4e5f6
Revises: ddd36f5de224
Create Date: 2026-10-29
"""
from alembic import op
import sqlalchemy as sa


revision = 'a1b2c3d4e5f6'
down_revision = 'ddd36f5de224'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('orders') as batch_op:
        batch_op.add_column(sa.Column(
            'payment_method', sa.String(length=20), nullable=False, server_default='cod'
        ))
        batch_op.add_column(sa.Column(
            'payment_status', sa.String(length=30), nullable=False, server_default='unpaid'
        ))
        batch_op.add_column(sa.Column('payment_proof', sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column(
            'fulfillment_method', sa.String(length=30), nullable=False, server_default='pickup'
        ))

    op.create_table(
        'reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('product_id', sa.Integer(), nullable=False),
        sa.Column('rating', sa.Integer(), nullable=False),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.CheckConstraint('rating >= 1 AND rating <= 5', name='ck_reviews_rating_range'),
        sa.ForeignKeyConstraint(['product_id'], ['products.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'product_id', name='uq_review_user_product'),
    )
    with op.batch_alter_table('reviews') as batch_op:
        batch_op.create_index(batch_op.f('ix_reviews_product_id'), ['product_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_reviews_user_id'), ['user_id'], unique=False)

    op.create_table(
        'order_status_history',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('event_type', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('note', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('changed_by_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['changed_by_id'], ['users.id']),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('order_status_history') as batch_op:
        batch_op.create_index(
            batch_op.f('ix_order_status_history_order_id'), ['order_id'], unique=False
        )


def downgrade():
    with op.batch_alter_table('order_status_history') as batch_op:
        batch_op.drop_index(batch_op.f('ix_order_status_history_order_id'))
    op.drop_table('order_status_history')

    with op.batch_alter_table('reviews') as batch_op:
        batch_op.drop_index(batch_op.f('ix_reviews_user_id'))
        batch_op.drop_index(batch_op.f('ix_reviews_product_id'))
    op.drop_table('reviews')

    with op.batch_alter_table('orders') as batch_op:
        batch_op.drop_column('fulfillment_method')
        batch_op.drop_column('payment_proof')
        batch_op.drop_column('payment_status')
        batch_op.drop_column('payment_method')
