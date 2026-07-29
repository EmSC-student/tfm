"""
Servicio de asignación ergonómica automática para el Bloque A.
Analiza los datos del calentamiento y propone qué tareas asignar al robot.
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

# Pesos por nivel de riesgo REBA (Insignificante no penaliza)
REBA_WEIGHTS = {
    "Insignificante": 0,
    "Bajo":           1,
    "Medio":          2,
    "Alto":           3,
    "Muy alto":       4,
}

# Pesos por nivel de riesgo RULA (Aceptable no penaliza)
RULA_WEIGHTS = {
    "Aceptable":      0,
    "Investigar":     1,
    "Cambiar pronto": 2,
    "Cambiar ya":     3,
}


FORCED_ROBOT_TASKS = {"Screw-W23", "Screw-W13", "Screw-W1"}

class ErgonomicsAssignmentService:
    """
    Calcula la asignación óptima de tareas para el Bloque A
    basándose en los datos ergonómicos del calentamiento.
    """

    def __init__(self, log_dir: str = "log_files"):
        self.log_dir = Path(log_dir)

    # ──────────────────────────────────────────
    # Carga de datos del calentamiento
    # ──────────────────────────────────────────

    def load_tester_ergonomics(self, participant_id: str) -> Dict[str, Any]:
        """
        Lee el log JSONL y extrae los eventos ergonomics_task_summary
        del participante durante la fase tester.
        Devuelve {task_id: {duration_s, reba_time_s, rula_time_s}}
        """
        log_file = self.log_dir / "data_logging.jsonl"
        if not log_file.exists():
            logger.warning(f"No se encontró el log: {log_file}")
            return {}

        task_data: Dict[str, Any] = {}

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

                    # Solo eventos ergonómicos del participante en modo tester
                    if event.get("event_type") != "ergonomics_task_summary":
                        continue
                    if event.get("participant_id") != participant_id:
                        continue
                    if event.get("mode") not in ("tester", "ergo_measurement"):
                        continue

                    task_id   = event.get("task_name")
                    duration  = float(event.get("duration_s", 0))
                    details   = event.get("details", {})
                    reba_time = details.get("reba_time_s", {})
                    rula_time = details.get("rula_time_s", {})

                    if task_id and duration > 0:
                        task_data[task_id] = {
                            "duration_s":   duration,
                            "reba_time_s":  reba_time,
                            "rula_time_s":  rula_time,
                        }

        except Exception as e:
            logger.error(f"Error leyendo log ergonómico: {e}")

        logger.info(
            f"Datos ergonómicos cargados para '{participant_id}': "
            f"{len(task_data)} tareas"
        )
        return task_data

    # ──────────────────────────────────────────
    # Cálculo de scores
    # ──────────────────────────────────────────

    def compute_ergonomic_score(
        self,
        duration_s: float,
        reba_time_s: Dict[str, float],
        rula_time_s: Dict[str, float],
    ) -> float:
        """
        Calcula el score ergonómico combinado REBA+RULA normalizado por duración.
        Score más alto = postura más problemática.
        """
        if duration_s <= 0:
            return 0.0

        # Score REBA: suma ponderada del tiempo en cada nivel
        reba_score = sum(
            reba_time_s.get(nivel, 0.0) * peso
            for nivel, peso in REBA_WEIGHTS.items()
        ) / duration_s

        # Score RULA: suma ponderada del tiempo en cada nivel
        rula_score = sum(
            rula_time_s.get(nivel, 0.0) * peso
            for nivel, peso in RULA_WEIGHTS.items()
        ) / duration_s

        return (reba_score + rula_score) / 2.0

    def normalize_scores(
        self, scores: Dict[str, float]
    ) -> Dict[str, float]:
        """
        Normalización min-max entre 0 y 1.
        Permite comparar entre participantes.
        """
        if not scores:
            return {}
        min_s = min(scores.values())
        max_s = max(scores.values())
        rng   = max_s - min_s

        if rng == 0:
            return {k: 0.5 for k in scores}

        return {k: round((v - min_s) / rng, 4) for k, v in scores.items()}

    # ──────────────────────────────────────────
    # Propuesta de asignación
    # ──────────────────────────────────────────

    def propose_assignment(
        self,
        participant_id: str,
        tasks: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Genera la propuesta de asignación para el Bloque A.

        tasks: lista de tareas con campos task_id, fixed_to_human, actor
        Devuelve la propuesta con scores y asignaciones sugeridas.
        """
        # 1. Cargar datos del calentamiento
        ergo_data = self.load_tester_ergonomics(participant_id)

        # 2. Separar tareas elegibles para el robot
        eligible   = []   # pueden ir al robot
        fixed      = []   # solo humano

        for task in tasks:
            tid          = task.get("task_id") or task.get("name", "")
            fixed_human  = bool(task.get("fixed_to_human") or task.get("fixedToHuman"))
            if fixed_human:
                fixed.append(tid)
            else:
                eligible.append(tid)

        # 3. Calcular scores para tareas elegibles
        raw_scores: Dict[str, float] = {}
        for tid in eligible:
            data = ergo_data.get(tid)
            if data:
                raw_scores[tid] = self.compute_ergonomic_score(
                    data["duration_s"],
                    data["reba_time_s"],
                    data["rula_time_s"],
                )
            else:
                # Sin datos → score 0 (asignar al humano por defecto)
                raw_scores[tid] = 0.0

        # 4. Normalizar scores
        normalized = self.normalize_scores(raw_scores)

        for tid in FORCED_ROBOT_TASKS:
            if tid in normalized:
                normalized[tid] = 1.0

        # 5. Calcular cuántas tareas puede asumir el robot
        max_robot = len(eligible)

        # 6. Ordenar por score descendente y asignar
        sorted_tasks = sorted(
            eligible,
            key=lambda tid: normalized.get(tid, 0.0),
            reverse=True
        )

        proposed: Dict[str, str] = {}
        robot_count = 0

        for tid in sorted_tasks:
            if robot_count < max_robot and normalized.get(tid, 0.0) >= 0.50:
                proposed[tid]  = "ROBOT"
                robot_count   += 1
            else:
                proposed[tid] = "HUMAN1"

        # Las tareas fijas siempre al humano
        for tid in fixed:
            proposed[tid] = "HUMAN1"

        # 7. Construir respuesta detallada
        task_details = []
        for task in tasks:
            tid         = task.get("task_id") or task.get("name", "")
            is_fixed    = tid in fixed
            ergo        = ergo_data.get(tid, {})
            task_details.append({
                "task_id":          tid,
                "description":      task.get("description", ""),
                "fixed_to_human":   is_fixed,
                "proposed_actor":   proposed.get(tid, "HUMAN1"),
                "raw_score":        round(raw_scores.get(tid, 0.0), 4),
                "normalized_score": round(normalized.get(tid, 0.0), 4),
                "duration_s":       ergo.get("duration_s", 0),
                "has_ergo_data":    bool(ergo),
            })

        # Ordenar: primero las asignadas al robot (mayor score primero)
        task_details.sort(
            key=lambda x: (x["proposed_actor"] != "ROBOT", -x["normalized_score"])
        )

        return {
            "participant_id":  participant_id,
            "total_tasks":     len(tasks),
            "eligible_tasks":  len(eligible),
            "fixed_tasks":     len(fixed),
            "max_robot_tasks": max_robot,
            "robot_count":     robot_count,
            "tasks":           task_details,
        }

    def save_confirmed_assignment(
        self,
        participant_id: str,
        confirmed_tasks: List[Dict[str, Any]],
        log_dir: str = "log_files",
    ) -> str:
        """
        Guarda la asignación confirmada por el experimentador en disco.
        Devuelve la ruta del archivo guardado.
        """
        path = Path(log_dir) / f"assignment_{participant_id}.json"
        data = {
            "participant_id": participant_id,
            "confirmed_tasks": confirmed_tasks,
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Asignación confirmada guardada: {path}")
        except Exception as e:
            logger.error(f"Error guardando asignación: {e}")
        return str(path)