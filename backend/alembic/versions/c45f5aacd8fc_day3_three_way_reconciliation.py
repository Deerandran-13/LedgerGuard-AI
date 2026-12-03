"""day3_three_way_reconciliation

Revision ID: c45f5aacd8fc
Revises: a39763d8bd64
Create Date: 2026-12-03 21:12:30.575204

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Text
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'c45f5aacd8fc'
down_revision: Union[str, None] = 'a39763d8bd64'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'discrepancies',
        sa.Column(
            'source_references',
            sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'),
            server_default='{}',
            nullable=False,
        ),
    )

    with op.batch_alter_table('reconciliations') as batch_op:
        batch_op.add_column(sa.Column('po_document_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('grn_document_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('invoice_document_id', sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column('outcome', sa.String(length=40), server_default='NEEDS_REVIEW', nullable=False)
        )
        batch_op.add_column(
            sa.Column(
                'line_item_matches',
                sa.JSON().with_variant(postgresql.JSONB(astext_type=Text()), 'postgresql'),
                server_default='[]',
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column('sie_provider', sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column('sie_embed_model', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('sie_rerank_model', sa.String(length=120), nullable=True))
        batch_op.add_column(
            sa.Column('processing_duration_ms', sa.Integer(), server_default='0', nullable=False)
        )
        batch_op.add_column(sa.Column('reviewed_by', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('review_decision', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('review_notes', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.alter_column('invoice_id', existing_type=sa.CHAR(length=32), nullable=True)
        batch_op.create_foreign_key(
            'fk_reconciliations_po_doc', 'documents', ['po_document_id'], ['id'], ondelete='SET NULL'
        )
        batch_op.create_foreign_key(
            'fk_reconciliations_grn_doc', 'documents', ['grn_document_id'], ['id'], ondelete='SET NULL'
        )
        batch_op.create_foreign_key(
            'fk_reconciliations_inv_doc', 'documents', ['invoice_document_id'], ['id'], ondelete='SET NULL'
        )

    op.create_index(op.f('ix_reconciliations_grn_document_id'), 'reconciliations', ['grn_document_id'], unique=False)
    op.create_index(op.f('ix_reconciliations_invoice_document_id'), 'reconciliations', ['invoice_document_id'], unique=False)
    op.create_index(op.f('ix_reconciliations_outcome'), 'reconciliations', ['outcome'], unique=False)
    op.create_index(op.f('ix_reconciliations_po_document_id'), 'reconciliations', ['po_document_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_reconciliations_po_document_id'), table_name='reconciliations')
    op.drop_index(op.f('ix_reconciliations_outcome'), table_name='reconciliations')
    op.drop_index(op.f('ix_reconciliations_invoice_document_id'), table_name='reconciliations')
    op.drop_index(op.f('ix_reconciliations_grn_document_id'), table_name='reconciliations')

    with op.batch_alter_table('reconciliations') as batch_op:
        batch_op.drop_constraint('fk_reconciliations_inv_doc', type_='foreignkey')
        batch_op.drop_constraint('fk_reconciliations_grn_doc', type_='foreignkey')
        batch_op.drop_constraint('fk_reconciliations_po_doc', type_='foreignkey')
        batch_op.alter_column('invoice_id', existing_type=sa.CHAR(length=32), nullable=False)
        batch_op.drop_column('reviewed_at')
        batch_op.drop_column('review_notes')
        batch_op.drop_column('review_decision')
        batch_op.drop_column('reviewed_by')
        batch_op.drop_column('processing_duration_ms')
        batch_op.drop_column('sie_rerank_model')
        batch_op.drop_column('sie_embed_model')
        batch_op.drop_column('sie_provider')
        batch_op.drop_column('line_item_matches')
        batch_op.drop_column('outcome')
        batch_op.drop_column('invoice_document_id')
        batch_op.drop_column('grn_document_id')
        batch_op.drop_column('po_document_id')

    op.drop_column('discrepancies', 'source_references')
