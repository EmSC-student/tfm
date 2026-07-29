import logging
import re
from typing import Dict, Optional

logger = logging.getLogger(__name__)

SUPPLEMENT = 1.10  # 10% suplemento estándar

# Tiempos base MTM-2 en segundos, antes del suplemento
MTM_BASE_TIMES = {
    "base_light":   1.7,
    "hammer":       1.7,
    "hammerh":      1.5,
    "pilar":        1.9,
    "base_circ":    1.8,
    "circ":         2.0,
    "nut_circ":     3.5,
    "check":        2.0,
}


def classify_task(task_id: str) -> Optional[str]:
    """
    Clasifica una tarea según su task_id para asignarle un tipo MTM.
    """
    tid = task_id.strip()

    if tid.startswith("Check"):
        return "check"
    if tid.startswith("Insert-Cilinder"):
        return "hammerh"
    if tid.startswith("Cilinder base"):
        return "base_light"
    if tid.startswith("Cilinder") and not tid.startswith("Cilinder base"):
        return "hammer"
    if tid.startswith("Housing"):
        return "pilar"
    if tid.startswith("Weight-B-base") or tid.startswith("Weight-S-base") or tid.startswith("Weight-M-base"):
        return "base_circ"
    if tid.startswith("Weight") and not (tid.startswith("Weight-B-base") or tid.startswith("Weight-S-base") or tid.startswith("Weight-M-base")):
        return "circ"
    if tid.startswith("Screw-W"):
        return "nut_circ"

    return None


def get_mtm_time(task_id: str) -> float:
    """
    Devuelve el tiempo MTM estimado (con suplemento) para una tarea.
    Si no se puede clasificar, devuelve un valor por defecto conservador.
    """
    task_type = classify_task(task_id)
    if task_type is None:
        logger.warning(f"[MTM] Tarea '{task_id}' no clasificada, usando valor por defecto 2.0s")
        base_time = 2.0
    else:
        base_time = MTM_BASE_TIMES.get(task_type, 2.0)

    return round(base_time * SUPPLEMENT, 3)


def get_mtm_times_for_tasks(task_ids: list) -> Dict[str, float]:
    """
    Devuelve un diccionario {task_id: tiempo_mtm} para una lista de tareas.
    """
    return {tid: get_mtm_time(tid) for tid in task_ids}