"""Add virtual_tryon_sessions table for AI Virtual Try-On feature

Revision ID: 004_virtual_tryon_tables
Revises: 003_recommendation_tables
Create Date: 2026-11-30 15:55:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '004_virtual_tryon_tables'
down_revision: Union[str, None] = '003_recommendation_tables'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table('virtual_tryon_sessions'):
        op.create_table(
            'virtual_tryon_sessions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('tryon_uuid', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('product_id', sa.Integer(), nullable=False),
            sa.Column('garment_type', sa.String(length=30), nullable=False),
            sa.Column('consent_given', sa.Boolean(), nullable=False, server_default='true'),
            sa.Column('consent_timestamp', sa.DateTime(timezone=True), nullable=False),
            sa.Column('person_image_path', sa.String(length=500), nullable=False),
            sa.Column('generated_image_path', sa.String(length=500), nullable=True),
            sa.Column('validation_report', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('outfit_analysis', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column('status', sa.String(length=30), nullable=False, server_default='PENDING'),
            sa.Column('is_mock', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('error_message', sa.Text(), nullable=True),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_virtual_tryon_sessions_id'), 'virtual_tryon_sessions', ['id'], unique=False)
        op.create_index(op.f('ix_virtual_tryon_sessions_tryon_uuid'), 'virtual_tryon_sessions', ['tryon_uuid'], unique=True)
        op.create_index(op.f('ix_virtual_tryon_sessions_user_id'), 'virtual_tryon_sessions', ['user_id'], unique=False)
        op.create_index(op.f('ix_virtual_tryon_sessions_product_id'), 'virtual_tryon_sessions', ['product_id'], unique=False)
        op.create_index(op.f('ix_virtual_tryon_sessions_status'), 'virtual_tryon_sessions', ['status'], unique=False)
        op.create_index(op.f('ix_virtual_tryon_sessions_expires_at'), 'virtual_tryon_sessions', ['expires_at'], unique=False)
        op.create_index(op.f('ix_virtual_tryon_sessions_created_at'), 'virtual_tryon_sessions', ['created_at'], unique=False)
        op.create_index('ix_tryon_user_created', 'virtual_tryon_sessions', ['user_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_tryon_user_created', table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_created_at'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_expires_at'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_status'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_product_id'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_user_id'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_tryon_uuid'), table_name='virtual_tryon_sessions')
    op.drop_index(op.f('ix_virtual_tryon_sessions_id'), table_name='virtual_tryon_sessions')
    op.drop_table('virtual_tryon_sessions')
