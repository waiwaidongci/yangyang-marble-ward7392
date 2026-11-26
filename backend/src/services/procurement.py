"""Persistence and optimistic-concurrency service for box procurement."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select

from src.constants.workflow import RunStatus
from src.domain.procurement import (
    ProcurementStaleError,
    assert_downloadable,
    change_quote_prices,
    normalize_boxes,
    plan_procurement,
)
from src.models.procurement import ProcurementPlanRecord
from src.models.run import Run
from src.services.audit import record
from src.utils.time import utc_stamp

DEFAULT_TABLE = 'procurement_boxes'
TABLE_ALIASES = {
    'procurement_boxes': 'boxes',
    'selected_boxes': 'boxes',
    'boxes': 'boxes',
    'box_quotes': 'boxes',
    'quotes': 'boxes',
    'procurement_members': 'members',
    'members': 'members',
    'member_rows': 'members',
    'kit_members': 'members',
    'procurement_candidates': 'candidates',
    'candidates': 'candidates',
    'procurement_plan': 'summary',
    'procurement': 'summary',
    'summary': 'summary',
}


def fingerprint_quotes(quotes: list[dict]) -> str:
    payload = json.dumps(quotes, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def _public_quotes(boxes: list[dict]) -> list[dict]:
    return [{key: value for key, value in box.items() if key != 'price_decimal'} for box in boxes]


def _load_run(session, run_id: int) -> Run:
    run = session.get(Run, run_id)
    if run is None:
        raise LookupError('找不到来源计算运行')
    if run.status != RunStatus.COMPLETED or not isinstance(run.result, dict):
        raise HTTPException(409, '只有已成功完成的运行可以试拼采购箱')
    return run


def get_record(session, plan_id: int, *, lock: bool = False) -> ProcurementPlanRecord:
    statement = select(ProcurementPlanRecord).where(ProcurementPlanRecord.id == plan_id)
    if lock:
        statement = statement.with_for_update()
    item = session.scalar(statement)
    if item is None:
        raise LookupError('找不到采购试算')
    return item


def info(item: ProcurementPlanRecord, *, detail: bool = False) -> dict:
    fields = ('id', 'base_run_id', 'dataset_id', 'required_kits', 'quote_version',
              'quote_fingerprint', 'trial_sequence', 'active_trial_id', 'completed_trial_id',
              'status', 'stale', 'download_allowed', 'created_at', 'error')
    data = {key: getattr(item, key) for key in fields}
    data['quotes'] = item.quotes
    if detail:
        data['recommendation'] = item.recommendation
    return data


def list_plans(session, actor, base_run_id: int | None = None) -> list[dict]:
    statement = select(ProcurementPlanRecord).order_by(ProcurementPlanRecord.id.desc()).limit(100)
    if base_run_id is not None:
        statement = statement.where(ProcurementPlanRecord.base_run_id == base_run_id)
    rows = session.scalars(statement).all()
    return [info(row) for row in rows]


def latest_for_run(session, run_id: int) -> ProcurementPlanRecord | None:
    return session.scalar(select(ProcurementPlanRecord).where(
        ProcurementPlanRecord.base_run_id == run_id).order_by(
        ProcurementPlanRecord.id.desc()).limit(1))


def create_plan(session, payload, actor) -> dict:
    run = _load_run(session, payload.base_run_id)
    boxes = normalize_boxes(payload.boxes)
    quotes = _public_quotes(boxes)
    item = ProcurementPlanRecord(
        base_run_id=run.id, dataset_id=run.dataset_id, created_by=actor.id,
        created_at=utc_stamp(), required_kits=payload.required_kits, quotes=quotes,
        quote_version=1, quote_fingerprint=fingerprint_quotes(quotes), trial_sequence=0,
        status='draft', stale=True, download_allowed=False)
    session.add(item)
    session.flush()
    record(session, 'procurement.created', item.id, actor.id)
    if payload.auto_recalculate:
        _run_trial(session, item, run, payload.settings or run.settings or {}, actor, commit=False)
    session.commit()
    return info(item, detail=True)


def _calculate(run: Run, quotes: list[dict], required_kits: int, settings_override: dict | None = None) -> dict:
    settings = {**(run.settings or {}), **(settings_override or {})}
    return plan_procurement(run.result, quotes, required_kits, settings=settings)


def _run_trial(session, item: ProcurementPlanRecord, run: Run, settings_override: dict | None,
               actor, *, commit: bool = True) -> dict:
    token = _start_trial_locked(session, item, actor, commit=False)
    expected_version = item.quote_version
    try:
        recommendation = _calculate(run, item.quotes, item.required_kits, settings_override)
    except Exception as error:
        item.status = 'failed'
        item.error = str(error)
        item.active_trial_id = None
        item.download_allowed = False
        item.stale = True
        session.commit() if commit else None
        raise
    complete_trial(session, item.id, token, recommendation, expected_version, actor, commit=commit)
    return recommendation


def _start_trial_locked(session, item: ProcurementPlanRecord, actor, *, commit: bool = True,
                        trial_id: str | None = None) -> str:
    item.trial_sequence += 1
    token = trial_id or f'procurement-{item.id}-trial-{item.trial_sequence}'
    item.active_trial_id = token
    item.status = 'calculating'
    item.stale = True
    item.download_allowed = False
    item.error = None
    record(session, 'procurement.trial_started', item.id, actor.id if actor else None)
    if commit:
        session.commit()
    return token


def start_trial(session, plan_id: int, payload, actor) -> dict:
    item = get_record(session, plan_id, lock=True)
    token = _start_trial_locked(session, item, actor, trial_id=getattr(payload, 'trial_id', None))
    session.commit()
    return {'procurement_id': item.id, 'trial_id': token,
            'quote_version': item.quote_version, 'status': item.status}


def recalculate(session, plan_id: int, actor, settings_override: dict | None = None) -> dict:
    # Start transaction commits so a concurrent price update can interleave.
    item = get_record(session, plan_id, lock=True)
    token = _start_trial_locked(session, item, actor)
    session.commit()

    run = _load_run(session, item.base_run_id)
    expected_version = item.quote_version
    try:
        recommendation = _calculate(run, item.quotes, item.required_kits, settings_override)
    except Exception as error:
        failed = get_record(session, plan_id, lock=True)
        if failed.active_trial_id == token:
            failed.status = 'failed'
            failed.error = str(error)
            failed.active_trial_id = None
            failed.download_allowed = False
            session.commit()
        raise ValueError(str(error)) from error

    complete_trial(session, plan_id, token, recommendation, expected_version, actor)
    return get_detail(session, plan_id, actor)


def complete_trial(session, plan_id: int, trial_id: str, recommendation: dict,
                   expected_quote_version: int, actor=None, *, commit: bool = True) -> None:
    item = get_record(session, plan_id, lock=True)
    if item.quote_version != expected_quote_version or item.active_trial_id != trial_id:
        # A price update has won.  Do not touch recommendation/download flags:
        # the invalidation transaction has already cleared them.
        record(session, 'procurement.trial_rejected_stale', item.id, actor.id if actor else None)
        if commit:
            session.commit()
        raise HTTPException(409, '报价已变更，本次旧试算结果失效；请按最新报价重新计算后下载。')
    item.recommendation = recommendation
    item.status = 'ready' if recommendation.get('feasible', recommendation.get('status') == 'ready') else 'no_solution'
    item.stale = False
    item.download_allowed = True
    item.active_trial_id = None
    item.completed_trial_id = trial_id
    item.error = None
    record(session, 'procurement.trial_completed', item.id, actor.id if actor else None)
    if commit:
        session.commit()


def update_prices(session, plan_id: int, payload, actor) -> dict:
    item = get_record(session, plan_id, lock=True)
    if payload.prices is not None:
        changes = payload.prices
    else:
        changes = [{'box_id': payload.box_id, 'price': payload.price}]
    state = change_quote_prices({
        'quote_version': item.quote_version,
        'quotes': [dict(quote) for quote in item.quotes],
    }, changes)
    item.quotes = state['quotes']
    item.quote_version = state['quote_version']
    item.quote_fingerprint = fingerprint_quotes(item.quotes)
    item.status = 'stale'
    item.stale = True
    item.download_allowed = False
    item.active_trial_id = None
    item.completed_trial_id = None
    item.recommendation = None
    record(session, 'procurement.prices_changed', item.id, actor.id)
    session.commit()
    return info(item)


def get_detail(session, plan_id: int, actor) -> dict:
    return info(get_record(session, plan_id), detail=True)


def assert_export_allowed(item: ProcurementPlanRecord, trial_id: str | None = None) -> None:
    state = {
        'quote_version': item.quote_version,
        'stale': item.stale,
        'download_allowed': item.download_allowed,
        'download_ready': item.download_allowed,
        'completed_trial_id': item.completed_trial_id,
        'current_trial_id': item.completed_trial_id,
        'recommendation': item.recommendation or {},
    }
    try:
        assert_downloadable(state, trial_id)
    except ProcurementStaleError as error:
        raise HTTPException(409, str(error)) from error


def _scalar_candidate(candidate: dict) -> dict:
    return {
        'feasible': candidate.get('feasible'),
        'box_ids': ','.join(candidate.get('box_ids', [])),
        'box_nos': ','.join(map(str, candidate.get('box_nos', []))),
        'total_price': candidate.get('total_price'),
        'class_ready_kits': candidate.get('class_ready_kits'),
        'ready_kits': candidate.get('ready_kits'),
        'preserved': candidate.get('preserved'),
        'missing_protected_piece_ids': ','.join(candidate.get('missing_protected_piece_ids', [])),
        'clusters': candidate.get('clusters'),
    }


def export_table(session, plan_id: int, key: str, actor, trial_id: str | None = None) -> dict:
    item = get_record(session, plan_id)
    assert_export_allowed(item, trial_id)
    kind = TABLE_ALIASES.get(key, TABLE_ALIASES[DEFAULT_TABLE])
    rec = item.recommendation or {}
    if kind == 'members':
        columns = ['group_id', 'id', 'origin', 'box_id', 'kit_status', 'ready', 'reason',
                   'long_mm', 'short_mm', 'tone_lstar']
        labels = {column: column for column in columns}
        rows = rec.get('member_rows', [])
        return {'key': key, 'title': '采购试拼成员', 'columns': columns, 'labels': labels, 'rows': rows}
    if kind == 'candidates':
        columns = ['feasible', 'box_ids', 'box_nos', 'total_price', 'class_ready_kits',
                   'ready_kits', 'preserved', 'missing_protected_piece_ids', 'clusters']
        labels = {column: column for column in columns}
        rows = [_scalar_candidate(row) for row in rec.get('candidates', [])]
        return {'key': key, 'title': '箱组合比选', 'columns': columns, 'labels': labels, 'rows': rows}
    if kind == 'summary':
        columns = ['status', 'feasible', 'box_ids', 'box_nos', 'total_price', 'target_kits',
                   'class_ready_kits', 'recommended_clusters', 'preserved', 'reason']
        labels = {column: column for column in columns}
        row = {key: rec.get(key) for key in columns}
        row['box_ids'] = ','.join(rec.get('box_ids', []))
        row['box_nos'] = ','.join(map(str, rec.get('box_nos', [])))
        rows = [row]
        return {'key': key, 'title': '采购建议', 'columns': columns, 'labels': labels, 'rows': rows}

    candidate = rec.get('solution') or rec
    rows = candidate.get('boxes', candidate.get('selected_boxes', [])) if rec.get('feasible') else []
    columns = ['box_no', 'box_id', 'price', 'piece_count']
    labels = {'box_no': '箱号', 'box_id': '箱编号', 'price': '报价', 'piece_count': '料件数'}
    return {'key': key, 'title': '建议整箱采购清单', 'columns': columns, 'labels': labels, 'rows': rows}
