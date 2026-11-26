from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.config.database import Base


class ProcurementPlanRecord(Base):
    """Quote set, optimistic revision and latest trial for box purchasing."""

    __tablename__ = 'procurement_plans'

    id: Mapped[int] = mapped_column(primary_key=True)
    base_run_id: Mapped[int] = mapped_column(ForeignKey('analysis_runs.id'), index=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey('datasets.id'), index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey('accounts.id'))
    created_at: Mapped[str] = mapped_column(String(32), index=True)
    required_kits: Mapped[int] = mapped_column(Integer)
    quotes: Mapped[list] = mapped_column(JSON)
    quote_version: Mapped[int] = mapped_column(Integer, default=1)
    quote_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    trial_sequence: Mapped[int] = mapped_column(Integer, default=0)
    active_trial_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    completed_trial_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24), index=True)
    stale: Mapped[bool] = mapped_column(Boolean, default=True)
    download_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    recommendation: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
