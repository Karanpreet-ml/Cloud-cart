"""Add user_interactions and user_category_preferences tables for AI recommendation engine

Revision ID: 003_recommendation_tables
Revises: 002_auth_tokens_and_roles
Create Date: 2026-11-30 10:58:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '003_recommendation_tables'
down_revision: Union[str, None] = '002_auth_tokens_and_roles'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    if not insp.has_table('user_interactions'):
        op.create_table(
            'user_interactions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True),
            sa.Column('session_id', sa.String(length=100), nullable=True),
            sa.Column('product_id', sa.Integer(), nullable=False),
            sa.Column('category_id', sa.Integer(), nullable=True),
            sa.Column('interaction_type', sa.String(length=30), nullable=False),
            sa.Column('weight', sa.Float(), nullable=False, server_default='1.0'),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['product_id'], ['products.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id')
        )
        op.create_index(op.f('ix_user_interactions_id'), 'user_interactions', ['id'], unique=False)
        op.create_index(op.f('ix_user_interactions_user_id'), 'user_interactions', ['user_id'], unique=False)
        op.create_index(op.f('ix_user_interactions_session_id'), 'user_interactions', ['session_id'], unique=False)
        op.create_index(op.f('ix_user_interactions_product_id'), 'user_interactions', ['product_id'], unique=False)
        op.create_index(op.f('ix_user_interactions_category_id'), 'user_interactions', ['category_id'], unique=False)
        op.create_index(op.f('ix_user_interactions_interaction_type'), 'user_interactions', ['interaction_type'], unique=False)
        op.create_index(op.f('ix_user_interactions_created_at'), 'user_interactions', ['created_at'], unique=False)
        op.create_index('ix_user_interactions_user_created', 'user_interactions', ['user_id', 'created_at'], unique=False)
        op.create_index('ix_user_interactions_session_created', 'user_interactions', ['session_id', 'created_at'], unique=False)

    if not insp.has_table('user_category_preferences'):
        op.create_table(
            'user_category_preferences',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True),
            sa.Column('session_id', sa.String(length=100), nullable=True),
            sa.Column('category_id', sa.Integer(), nullable=False),
            sa.Column('preference_score', sa.Float(), nullable=False, server_default='0.0'),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['category_id'], ['categories.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('user_id', 'category_id', name='uq_user_category_pref'),
            sa.UniqueConstraint('session_id', 'category_id', name='uq_session_category_pref'),
        )
        op.create_index(op.f('ix_user_category_preferences_id'), 'user_category_preferences', ['id'], unique=False)
        op.create_index(op.f('ix_user_category_preferences_user_id'), 'user_category_preferences', ['user_id'], unique=False)
        op.create_index(op.f('ix_user_category_preferences_session_id'), 'user_category_preferences', ['session_id'], unique=False)
        op.create_index(op.f('ix_user_category_preferences_category_id'), 'user_category_preferences', ['category_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_user_category_preferences_category_id'), table_name='user_category_preferences')
    op.drop_index(op.f('ix_user_category_preferences_session_id'), table_name='user_category_preferences')
    op.drop_index(op.f('ix_user_category_preferences_user_id'), table_name='user_category_preferences')
    op.drop_index(op.f('ix_user_category_preferences_id'), table_name='user_category_preferences')
    op.drop_table('user_category_preferences')

    op.drop_index('ix_user_interactions_session_created', table_name='user_interactions')
    op.drop_index('ix_user_interactions_user_created', table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_created_at'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_interaction_type'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_category_id'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_product_id'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_session_id'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_user_id'), table_name='user_interactions')
    op.drop_index(op.f('ix_user_interactions_id'), table_name='user_interactions')
    op.drop_table('user_interactions')
