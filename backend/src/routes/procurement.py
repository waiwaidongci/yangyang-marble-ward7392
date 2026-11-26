from fastapi import APIRouter, Query

from src.controllers.dependencies import Actor, Db, Writer
from src.controllers.procurement import procurement_csv
from src.schemas.procurement import PriceUpdate, ProcurementCreate, RunProcurementCreate, TrialCreate
from src.services import procurement as service

router = APIRouter(prefix='/procurement', tags=['procurement'])
run_router = APIRouter(prefix='/runs', tags=['procurement'])


@router.get('')
def list_plans(session: Db, actor: Actor):
    return service.list_plans(session, actor)


@router.post('', status_code=201)
def create_plan(payload: ProcurementCreate, session: Db, actor: Writer):
    return service.create_plan(session, payload, actor)


@router.get('/{plan_id}')
def detail(plan_id: int, session: Db, actor: Actor):
    return service.get_detail(session, plan_id, actor)


@router.patch('/{plan_id}/prices')
def update_prices(plan_id: int, payload: PriceUpdate, session: Db, actor: Writer):
    return service.update_prices(session, plan_id, payload, actor)


@router.put('/{plan_id}/prices')
def put_prices(plan_id: int, payload: PriceUpdate, session: Db, actor: Writer):
    return service.update_prices(session, plan_id, payload, actor)


@router.post('/{plan_id}/recalculate', status_code=200)
def recalculate(plan_id: int, session: Db, actor: Writer):
    return service.recalculate(session, plan_id, actor)


@router.post('/{plan_id}/trials', status_code=200)
def run_trial(plan_id: int, session: Db, actor: Writer):
    return service.recalculate(session, plan_id, actor)


@router.post('/{plan_id}/trials/start', status_code=202)
def start_trial(plan_id: int, session: Db, actor: Writer, payload: TrialCreate | None = None):
    return service.start_trial(session, plan_id, payload, actor)


@router.get('/{plan_id}/download')
def download_default(plan_id: int, session: Db, actor: Actor, trial_id: str | None = Query(None)):
    return procurement_csv(session, plan_id, 'procurement_boxes', actor, trial_id)


@router.get('/{plan_id}/download/{key}')
def download_key(plan_id: int, key: str, session: Db, actor: Actor, trial_id: str | None = Query(None)):
    return procurement_csv(session, plan_id, key, actor, trial_id)


@router.get('/{plan_id}/export')
def export_default(plan_id: int, session: Db, actor: Actor, trial_id: str | None = Query(None)):
    return procurement_csv(session, plan_id, 'procurement_boxes', actor, trial_id)


@router.get('/{plan_id}/export/{key}')
def export_key(plan_id: int, key: str, session: Db, actor: Actor, trial_id: str | None = Query(None)):
    return procurement_csv(session, plan_id, key, actor, trial_id)


@router.get('/{plan_id}/trials/{trial_id}/export')
def export_trial(plan_id: int, trial_id: str, session: Db, actor: Actor, key: str = Query('procurement_boxes')):
    return procurement_csv(session, plan_id, key, actor, trial_id)


@run_router.get('/{run_id}/procurement')
def list_for_run(run_id: int, session: Db, actor: Actor):
    return service.list_plans(session, actor, base_run_id=run_id)


@run_router.post('/{run_id}/procurement', status_code=201)
def create_for_run(run_id: int, payload: RunProcurementCreate, session: Db, actor: Writer):
    return service.create_plan(session, payload.to_create(run_id), actor)


@run_router.post('/{run_id}/purchase-plan', status_code=201)
def create_purchase_plan_alias(run_id: int, payload: RunProcurementCreate, session: Db, actor: Writer):
    return service.create_plan(session, payload.to_create(run_id), actor)
