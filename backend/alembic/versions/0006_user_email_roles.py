"""login by email, superadmin role, must_change_password

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-14 22:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column('app_users', 'username', new_column_name='email', type_=sa.String(length=254),
                    existing_type=sa.String(length=50), existing_nullable=False)
    op.add_column('app_users', sa.Column('must_change_password', sa.Boolean(), server_default='false', nullable=False))
    op.alter_column('audit_logs', 'username', type_=sa.String(length=254), existing_type=sa.String(length=50))
    op.add_column('audit_logs', sa.Column('ip', sa.String(length=64), nullable=True))
    op.create_index('ix_audit_logs_action', 'audit_logs', ['action'])
    # old username-only accounts cannot log in by email; keep them, but disabled
    op.execute("UPDATE app_users SET is_active = false, token_version = token_version + 1 WHERE email NOT LIKE '%@%'")


def downgrade() -> None:
    op.drop_index('ix_audit_logs_action', table_name='audit_logs')
    op.drop_column('audit_logs', 'ip')
    op.alter_column('audit_logs', 'username', type_=sa.String(length=50), existing_type=sa.String(length=254))
    op.drop_column('app_users', 'must_change_password')
    op.alter_column('app_users', 'email', new_column_name='username', type_=sa.String(length=50),
                    existing_type=sa.String(length=254), existing_nullable=False)
