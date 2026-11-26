from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProcurementCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    base_run_id: int = Field(gt=0)
    required_kits: int | None = Field(default=None, ge=0, le=10_000)
    target_kits: int | None = Field(default=None, ge=0, le=10_000)
    boxes: list[dict[str, Any]] = Field(min_length=1, max_length=8)
    settings: dict[str, float] = Field(default_factory=dict, max_length=20)
    auto_recalculate: bool = True

    @model_validator(mode='after')
    def target_present(self):
        if self.required_kits is None:
            self.required_kits = self.target_kits
        if self.required_kits is None:
            raise ValueError('必须提供 required_kits 或 target_kits')
        return self


class RunProcurementCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    required_kits: int | None = Field(default=None, ge=0, le=10_000)
    target_kits: int | None = Field(default=None, ge=0, le=10_000)
    boxes: list[dict[str, Any]] = Field(min_length=1, max_length=8)
    settings: dict[str, float] = Field(default_factory=dict, max_length=20)
    auto_recalculate: bool = True

    @model_validator(mode='after')
    def target_present(self):
        if self.required_kits is None:
            self.required_kits = self.target_kits
        if self.required_kits is None:
            raise ValueError('必须提供 required_kits 或 target_kits')
        return self

    def to_create(self, run_id: int) -> 'ProcurementCreate':
        return ProcurementCreate(base_run_id=run_id, required_kits=self.required_kits,
                                 target_kits=self.target_kits, boxes=self.boxes,
                                 settings=self.settings, auto_recalculate=self.auto_recalculate)


class PriceUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    box_id: str | int | None = None
    price: float | None = Field(default=None, ge=0)
    prices: dict[str, float | str] | list[dict[str, Any]] | None = None

    @model_validator(mode='after')
    def require_change(self):
        if self.prices is None and (self.box_id is None or self.price is None):
            raise ValueError('请提供 box_id 与 price，或提供 prices 批量改价')
        return self


class TrialCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')

    trial_id: str | None = Field(default=None, max_length=64)


class ProcurementInfo(BaseModel):
    id: int
    base_run_id: int
    dataset_id: int
    required_kits: int
    quote_version: int
    status: str
    stale: bool
    download_allowed: bool
    trial_sequence: int
    active_trial_id: str | None
    completed_trial_id: str | None
