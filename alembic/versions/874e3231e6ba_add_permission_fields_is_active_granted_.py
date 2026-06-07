"""add permission fields (is_active, granted_by, updated_at)

Revision ID: 874e3231e6ba
Revises: b40c0cd18c9b
Create Date: 2026-06-08 03:24:34.682668

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '874e3231e6ba'
down_revision: Union[str, Sequence[str], None] = 'b40c0cd18c9b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('user_action_permissions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('1')))
        batch_op.add_column(sa.Column('granted_by', sa.Uuid(), nullable=False, server_default='00000000-0000-0000-0000-000000000000'))
        batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')))
        batch_op.create_foreign_key('fk_user_action_permissions_granted_by', 'users', ['granted_by'], ['id'])
    with op.batch_alter_table('user_action_permissions', schema=None) as batch_op:
        batch_op.alter_column('granted_by', server_default=None)
        batch_op.alter_column('is_active', server_default=None)
        batch_op.alter_column('updated_at', server_default=None)


def downgrade() -> None:
    with op.batch_alter_table('user_action_permissions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_user_action_permissions_granted_by', type_='foreignkey')
        batch_op.drop_column('updated_at')
        batch_op.drop_column('granted_by')
        batch_op.drop_column('is_active')
