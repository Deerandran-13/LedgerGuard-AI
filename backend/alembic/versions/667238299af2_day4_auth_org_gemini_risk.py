"""day4_auth_org_gemini_risk

Revision ID: 667238299af2
Revises: c45f5aacd8fc
Create Date: 2026-12-03 21:23:31.239864

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '667238299af2'
down_revision: Union[str, None] = 'c45f5aacd8fc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'organizations',
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('gstin', sa.String(length=15), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_organizations_gstin'), 'organizations', ['gstin'], unique=True)

    with op.batch_alter_table('audit_logs') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.Uuid(), nullable=True))
        batch_op.create_index(batch_op.f('ix_audit_logs_organization_id'), ['organization_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_audit_logs_org', 'organizations', ['organization_id'], ['id'], ondelete='CASCADE'
        )

    with op.batch_alter_table('documents') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.Uuid(), nullable=True))
        batch_op.create_index(batch_op.f('ix_documents_organization_id'), ['organization_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_documents_org', 'organizations', ['organization_id'], ['id'], ondelete='CASCADE'
        )

    with op.batch_alter_table('reconciliations') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column(
                'risk_explanation',
                sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'),
                nullable=True,
            )
        )
        batch_op.create_index(batch_op.f('ix_reconciliations_organization_id'), ['organization_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_reconciliations_org', 'organizations', ['organization_id'], ['id'], ondelete='CASCADE'
        )

    with op.batch_alter_table('users') as batch_op:
        batch_op.add_column(sa.Column('organization_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('password_hash', sa.String(length=255), nullable=True))
        batch_op.create_index(batch_op.f('ix_users_organization_id'), ['organization_id'], unique=False)
        batch_op.create_foreign_key(
            'fk_users_org', 'organizations', ['organization_id'], ['id'], ondelete='CASCADE'
        )


def downgrade() -> None:
    with op.batch_alter_table('users') as batch_op:
        batch_op.drop_constraint('fk_users_org', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_users_organization_id'))
        batch_op.drop_column('password_hash')
        batch_op.drop_column('organization_id')

    with op.batch_alter_table('reconciliations') as batch_op:
        batch_op.drop_constraint('fk_reconciliations_org', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_reconciliations_organization_id'))
        batch_op.drop_column('risk_explanation')
        batch_op.drop_column('organization_id')

    with op.batch_alter_table('documents') as batch_op:
        batch_op.drop_constraint('fk_documents_org', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_documents_organization_id'))
        batch_op.drop_column('organization_id')

    with op.batch_alter_table('audit_logs') as batch_op:
        batch_op.drop_constraint('fk_audit_logs_org', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_audit_logs_organization_id'))
        batch_op.drop_column('organization_id')

    op.drop_index(op.f('ix_organizations_gstin'), table_name='organizations')
    op.drop_table('organizations')
