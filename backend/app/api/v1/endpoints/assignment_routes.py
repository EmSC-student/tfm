"""
Endpoints para la asignación ergonómica automática (Bloque A).
"""

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any

from app.services.ergonomics_assignment_service import ErgonomicsAssignmentService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ergonomics-assignment", tags=["ergonomics-assignment"])

_assignment_service: Optional[ErgonomicsAssignmentService] = None
_orchestration_engine = None


def set_assignment_service(svc: ErgonomicsAssignmentService):
    global _assignment_service
    _assignment_service = svc


def set_orchestration_engine_ref(engine):
    global _orchestration_engine
    _orchestration_engine = engine


def get_service() -> ErgonomicsAssignmentService:
    if _assignment_service is None:
        raise HTTPException(
            status_code=503,
            detail="Assignment service not initialized"
        )
    return _assignment_service

_confirmed_participant: Optional[str] = None

def get_confirmed_participant() -> Optional[str]:
    return _confirmed_participant


class ConfirmAssignmentRequest(BaseModel):
    participant_id: str
    tasks: List[Dict[str, Any]]  # [{task_id, actor}, ...]


@router.get("/propose/{participant_id}")
def propose_assignment(participant_id: str):
    """
    Genera la propuesta automática de asignación para el Bloque A
    basándose en los datos ergonómicos del calentamiento.
    """
    svc = get_service()

    if _orchestration_engine is None:
        raise HTTPException(status_code=503, detail="Orchestration engine not available")

    # Obtener lista de tareas del orquestador
    tasks_overview = _orchestration_engine.get_all_tasks()
    tasks = tasks_overview.get("tasks", [])

    if not tasks:
        raise HTTPException(status_code=404, detail="No hay tareas cargadas")

    proposal = svc.propose_assignment(participant_id, tasks)
    return proposal

@router.get("/status")
def get_assignment_status():
    """Devuelve si la asignación del Bloque A ha sido confirmada."""
    return {
        "confirmed":            _confirmed_participant is not None,
        "confirmed_participant": _confirmed_participant,
    }

@router.post("/reset")
def reset_assignment_status():
    """Resetea el estado de confirmación."""
    global _confirmed_participant
    _confirmed_participant = None
    return {"status": "reset"}

@router.post("/confirm")
def confirm_assignment(req: ConfirmAssignmentRequest):
    """
    El experimentador confirma (o modifica) la propuesta.
    Aplica la asignación al orquestador y la guarda en disco.
    """
    svc = get_service()

    if _orchestration_engine is None:
        raise HTTPException(status_code=503, detail="Orchestration engine not available")

    # Validar que no se asignen tareas fixed_to_human al robot
    tasks_overview = _orchestration_engine.get_all_tasks()
    tasks_map = {t["task_id"]: t for t in tasks_overview.get("tasks", [])}

    errors = []
    for item in req.tasks:
        tid   = item.get("task_id")
        actor = item.get("actor", "HUMAN1")
        task  = tasks_map.get(tid, {})
        if actor == "ROBOT" and task.get("fixed_to_human"):
            errors.append(tid)

    if errors:
        raise HTTPException(
            status_code=400,
            detail=f"Tareas fixed_to_human no pueden asignarse al robot: {errors}"
        )

    # Aplicar al orquestador - desactivar pack constraints temporalmente
    applied = 0
    for item in req.tasks:
        tid   = item.get("task_id")
        actor = item.get("actor", "HUMAN1")
        if not tid or not tid.strip():
            continue
        if tid in _orchestration_engine.tasks:
            _orchestration_engine.tasks[tid].actor = actor
            applied += 1

    _orchestration_engine.apply_pack_constraints()
    _orchestration_engine.apply_unidirectional_constraints()
    try:
        _orchestration_engine.write_status_snapshot()
    except Exception as e:
        logger.warning(f"No se pudo escribir snapshot: {e}")

    # Aplicar pack constraints una sola vez al final
    _orchestration_engine.apply_pack_constraints()

    try:
        _orchestration_engine.write_status_snapshot()
    except Exception as e:
        logger.warning(f"No se pudo escribir snapshot: {e}")

    # Guardar en disco
    svc.save_confirmed_assignment(req.participant_id, req.tasks)

    global _confirmed_participant
    _confirmed_participant = req.participant_id

    logger.info(
        f"✅ Asignación confirmada para '{req.participant_id}': "
        f"{applied} tareas actualizadas"
    )
    return {
        "status":       "confirmed",
        "participant_id": req.participant_id,
        "applied":      applied,
    }