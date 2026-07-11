"""add call status fields to leads

Revision ID: b7039cb04c34
Revises: c1234567890a
Create Date: 2025-10-21 14:12:09.719846

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7039cb04c34'
down_revision: Union[str, Sequence[str], None] = 'c1234567890a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add call status tracking fields to leads table
    op.add_column('leads', sa.Column('call_status', sa.String(length=50), nullable=True, server_default='initiated'))
    op.add_column('leads', sa.Column('call_status_reason', sa.Text(), nullable=True))
    op.add_column('leads', sa.Column('call_status_updated_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Remove call status tracking fields from leads table
    op.drop_column('leads', 'call_status_updated_at')
    op.drop_column('leads', 'call_status_reason')
    op.drop_column('leads', 'call_status')
