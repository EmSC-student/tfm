import logging
import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from app.services.time_allocation_service import TimeAllocationService
from app.services.robot_timing_service import RobotTimingService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/time-allocation", tags=["time-allocation"])

_time_service:   Optional[TimeAllocationService] = None
_timing_service: Optional[RobotTimingService]    = None
_orchestration_engine                            = None
_logging_service                                 = None


def set_time_allocation_service(svc: TimeAllocationService):
    global _time_service
    _time_service = svc


def set_robot_timing_service(svc: RobotTimingService):
    global _timing_service
    _timing_service = svc


def set_orchestration_engine_ref(engine):
    global _orchestration_engine
    _orchestration_engine = engine


def set_logging_service_ref(svc):
    global _logging_service
    _logging_service = svc


def get_time_service() -> TimeAllocationService:
    if _time_service is None:
        raise HTTPException(status_code=503, detail="Time allocation service not initialized")
    return _time_service


def get_timing_service() -> RobotTimingService:
    if _timing_service is None:
        raise HTTPException(status_code=503, detail="Robot timing service not initialized")
    return _timing_service


class ConfirmTimeAssignmentRequest(BaseModel):
    participant_id: str
    tasks: List[Dict[str, Any]]


class RecordRobotTimeRequest(BaseModel):
    task_id:    str
    duration_s: float


@router.get("/propose/{participant_id}")
def propose_time_assignment(participant_id: str):
    """
    Genera la propuesta de asignación óptima para el Bloque A.
    Usa tiempos MTM estimados para el humano y tiempos medidos para el robot.
    """
    svc    = get_time_service()
    timing = get_timing_service()

    if _orchestration_engine is None:
        raise HTTPException(status_code=503, detail="Orchestration engine not available")

    # Obtener tareas
    tasks_overview = _orchestration_engine.get_all_tasks()
    tasks          = tasks_overview.get("tasks", [])
    if not tasks:
        raise HTTPException(status_code=404, detail="No hay tareas cargadas")

    # Tiempos del humano: estimación MTM (en vez de medición empírica)
    from app.services.mtm_service import get_mtm_times_for_tasks
    task_ids = [t["task_id"] for t in tasks]
    human_times = get_mtm_times_for_tasks(task_ids)

    # Obtener tiempos del robot
    robot_times = timing.get_all_times()

    proposal = svc.propose_assignment(
        tasks           = tasks,
        human_times     = human_times,
        robot_times     = robot_times,
        participant_id  = participant_id,
    )
    return proposal


@router.post("/confirm")
def confirm_time_assignment(req: ConfirmTimeAssignmentRequest):
    """
    El experimentador confirma la asignación del Bloque B.
    Aplica la asignación al orquestador y la guarda en disco.
    """
    svc = get_time_service()

    if _orchestration_engine is None:
        raise HTTPException(status_code=503, detail="Orchestration engine not available")

    # Validar fixed_to_human
    tasks_overview = _orchestration_engine.get_all_tasks()
    tasks_map      = {t["task_id"]: t for t in tasks_overview.get("tasks", [])}
    errors         = []
    for item in req.tasks:
        tid   = item.get("task_id")
        actor = item.get("actor", "HUMAN1")
        task  = tasks_map.get(tid, {})
        if actor == "ROBOT" and task.get("fixed_to_human"):
            errors.append(tid)
    if errors:
        raise HTTPException(
            status_code=400,
            detail=f"Tareas fixed_to_human no pueden ir al robot: {errors}"
        )

# 1) Asignar PRIMERO todos los actores propuestos, sin tocar packs todavía.
    #    (Importante: el modo experiment_time NO resetea actores, así que aquí
    #     sobrescribimos explícitamente el estado arrastrado del bloque anterior.)
    applied = 0
    for item in req.tasks:
        tid   = item.get("task_id")
        actor = item.get("actor", "HUMAN1")
        if not tid or not tid.strip():
            continue
        if tid in _orchestration_engine.tasks:
            _orchestration_engine.tasks[tid].actor = actor
            applied += 1

    # 2) UNA sola vez, ya con todos los actores fijados, aplicar restricciones.
    _orchestration_engine.apply_pack_constraints()
    _orchestration_engine.apply_unidirectional_constraints()

    # 3) Un único snapshot al final.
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

    # Aplicar pack constraints una sola vez al final
    _orchestration_engine.apply_pack_constraints()

    try:
        _orchestration_engine.write_status_snapshot()
    except Exception as e:
        logger.warning(f"No se pudo escribir snapshot: {e}")

    # Guardar en disco
    svc.save_confirmed_assignment(req.participant_id, req.tasks)

    return {
        "status":         "confirmed",
        "participant_id": req.participant_id,
        "applied":        applied,
    }


@router.post("/robot-times/record")
def record_robot_time(req: RecordRobotTimeRequest):
    """Guarda el tiempo medido de una tarea del robot."""
    timing = get_timing_service()
    timing.record_task_time(req.task_id, req.duration_s)
    return {
        "status":     "recorded",
        "task_id":    req.task_id,
        "duration_s": req.duration_s,
    }


@router.get("/robot-times")
def get_robot_times():
    """Devuelve todos los tiempos del robot guardados."""
    timing = get_timing_service()
    return timing.get_status()


@router.delete("/robot-times/{task_id}")
def delete_robot_time(task_id: str):
    """Elimina el tiempo de una tarea del robot."""
    timing = get_timing_service()
    if not timing.has_time(task_id):
        raise HTTPException(status_code=404, detail=f"No hay tiempo para {task_id}")
    timing._times.pop(task_id, None)
    timing._save()
    return {"status": "deleted", "task_id": task_id}


def _load_human_times_from_log(participant_id: str) -> Dict[str, float]:
    """
    Lee el log JSONL y extrae los tiempos de tareas humanas
    del participante durante la fase tester.
    """
    import json
    from pathlib import Path

    log_file   = Path("log_files") / "data_logging.jsonl"
    human_times: Dict[str, float] = {}

    if not log_file.exists():
        logger.warning(f"No se encontró el log: {log_file}")
        return human_times

    try:
        with open(log_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue

                if event.get("event_type") != "ergonomics_task_summary":
                    continue
                if event.get("participant_id") != participant_id:
                    continue
                if event.get("mode") not in ("tester", "ergo_measurement"):
                    continue

                task_id  = event.get("task_name")
                duration = float(event.get("duration_s", 0))
                if task_id and duration > 0:
                    human_times[task_id] = duration

    except Exception as e:
        logger.error(f"Error leyendo tiempos humanos: {e}")

    logger.info(
        f"Tiempos humanos cargados para '{participant_id}': "
        f"{len(human_times)} tareas"
    )
    return human_times