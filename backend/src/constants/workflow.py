from enum import StrEnum


class Role(StrEnum):
    ADMIN = 'admin'
    ANALYST = 'analyst'
    VIEWER = 'viewer'


class RunStatus(StrEnum):
    QUEUED = 'queued'
    RUNNING = 'running'
    COMPLETED = 'completed'
    FAILED = 'failed'


class Decision(StrEnum):
    APPROVED = 'approved'
    REJECTED = 'rejected'


class ProcurementStatus(StrEnum):
    DRAFT = 'draft'
    CALCULATING = 'calculating'
    READY = 'ready'
    NO_SOLUTION = 'no_solution'
    STALE = 'stale'
    FAILED = 'failed'
