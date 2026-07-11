"""add recording transcript and decline reason fields to leads

Revision ID: c1234567890a
Revises: d5f3a8b92c41
Create Date: 2025-10-15 00:00:00.000000
"""

from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c1234567890a'
down_revision: Union[str, Sequence[str], None] = 'd5f3a8b92c41'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add new fields for recording, transcript, and call tracking."""
    # Add decline reason
    op.add_column('leads', sa.Column('decline_reason', sa.Text(), nullable=True))

    # Add recording fields
    op.add_column('leads', sa.Column('recording_url', sa.Text(), nullable=True))
    op.add_column('leads', sa.Column('recording_sid', sa.String(50), nullable=True))

    # Add transcript fields
    op.add_column('leads', sa.Column('transcript_url', sa.Text(), nullable=True))
    op.add_column('leads', sa.Column('transcript_text', sa.Text(), nullable=True))

    # Add call attempt tracking
    op.add_column('leads', sa.Column('call_attempts', sa.Integer(), nullable=True, server_default='1'))
    op.add_column('leads', sa.Column('last_call_attempt', sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Remove the added fields."""
    op.drop_column('leads', 'last_call_attempt')
    op.drop_column('leads', 'call_attempts')
    op.drop_column('leads', 'transcript_text')
    op.drop_column('leads', 'transcript_url')
    op.drop_column('leads', 'recording_sid')
    op.drop_column('leads', 'recording_url')
    op.drop_column('leads', 'decline_reason')
