import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

logger = logging.getLogger(__name__)

class TimeAllocationService:
    """
    Calcula la asignación óptima de tareas para el Bloque B
    minimizando el tiempo total del experimento con dependencias.
    """

    # ──────────────────────────────────────────
    # Simulación con camino crítico
    # ──────────────────────────────────────────

    def simulate_experiment(
        self,
        tasks: List[Dict[str, Any]],
        assignment: Dict[str, str],
        human_times: Dict[str, float],
        robot_times: Dict[str, float],
        default_time: float = 10.0,
    ) -> Dict[str, Any]:
        """
        Simula el experimento con una asignación dada y devuelve
        el tiempo total real respetando dependencias.

        tasks: lista de tareas con task_id y dependencies
        assignment: {task_id: "ROBOT" | "HUMAN1"}
        human_times: tiempos medidos del humano en el calentamiento
        robot_times: tiempos medidos del robot
        default_time: tiempo por defecto si no hay datos
        """
        # Construir mapa de tareas
        task_map = {t["task_id"]: t for t in tasks}

        # Calcular tiempo de cada tarea según actor asignado
        def get_duration(task_id: str) -> float:
            actor = assignment.get(task_id, "HUMAN1")
            if actor == "ROBOT":
                return robot_times.get(task_id, default_time)
            else:
                return human_times.get(task_id, default_time)

        # Calcular earliest finish time para cada tarea
        finish_times: Dict[str, float] = {}
        actor_free_at: Dict[str, float] = {"ROBOT": 0.0, "HUMAN1": 0.0}

        def compute_finish(task_id: str, visited: set) -> float:
            if task_id in finish_times:
                return finish_times[task_id]
            if task_id in visited:
                logger.warning(f"Ciclo detectado en dependencias: {task_id}")
                return 0.0

            visited.add(task_id)
            task = task_map.get(task_id)
            if not task:
                return 0.0

            deps = task.get("dependencies", [])
            dep_finish = max(
                (compute_finish(d, visited) for d in deps if d in task_map),
                default=0.0
            )

            actor  = assignment.get(task_id, "HUMAN1")
            start  = max(dep_finish, actor_free_at.get(actor, 0.0))
            finish = start + get_duration(task_id)

            actor_free_at[actor] = finish
            finish_times[task_id] = finish
            return finish

        # Procesar tareas en orden topológico
        for task in tasks:
            compute_finish(task["task_id"], set())

        total_time = max(finish_times.values()) if finish_times else 0.0

        return {
            "total_time_s":  round(total_time, 2),
            "finish_times":  finish_times,
            "actor_free_at": actor_free_at,
        }

    # ──────────────────────────────────────────
    # Algoritmo de optimización
    # ──────────────────────────────────────────

    def propose_assignment(
        self,
        tasks: List[Dict[str, Any]],
        human_times: Dict[str, float],
        robot_times: Dict[str, float],
        participant_id: str = "unknown",
    ) -> Dict[str, Any]:
        """
        Genera la propuesta de asignación óptima para el Bloque B.
        Usa un algoritmo greedy con camino crítico.
        """
        # Separar tareas elegibles y fijas
        eligible = []
        fixed    = []

        for task in tasks:
            tid       = task.get("task_id", "")
            is_fixed  = bool(task.get("fixed_to_human") or task.get("fixedToHuman"))
            if is_fixed:
                fixed.append(tid)
            else:
                eligible.append(tid)

        total_tasks   = len(tasks)
        max_robot     = len(eligible)
        max_human     = total_tasks

        # Asignación inicial: todo al humano
        assignment = {t["task_id"]: "HUMAN1" for t in tasks}

        # Tareas fijas siempre al humano
        for tid in fixed:
            assignment[tid] = "HUMAN1"

        # Calcular tiempo base (todo humano)
        base_result   = self.simulate_experiment(
            tasks, assignment, human_times, robot_times
        )
        best_time     = base_result["total_time_s"]
        best_assignment = dict(assignment)

        # Calcular ganancia de asignar cada tarea elegible al robot
        gains = []
        for tid in eligible:
            if not robot_times.get(tid):
                continue
            test_assignment       = dict(assignment)
            test_assignment[tid]  = "ROBOT"
            result = self.simulate_experiment(
                tasks, test_assignment, human_times, robot_times
            )
            gain = best_time - result["total_time_s"]
            gains.append((tid, gain, result["total_time_s"]))

        # Ordenar por ganancia descendente
        gains.sort(key=lambda x: -x[1])

        # Asignar al robot las tareas con mayor ganancia respetando límites
        robot_count = 0
        for tid, gain, _ in gains:
            if gain <= 0:
                continue  # solo asignar al robot si realmente ahorra tiempo
            best_assignment[tid] = "ROBOT"
            robot_count += 1
            result    = self.simulate_experiment(
                tasks, best_assignment, human_times, robot_times
            )
            best_time = result["total_time_s"]

        # Simular resultado final
        final_result = self.simulate_experiment(
            tasks, best_assignment, human_times, robot_times
        )

        # Construir detalles por tarea
        task_details = []
        for task in tasks:
            tid      = task.get("task_id", "")
            is_fixed = bool(task.get("fixed_to_human") or task.get("fixedToHuman"))
            task_details.append({
                "task_id":        tid,
                "description":    task.get("description", ""),
                "fixed_to_human": is_fixed,
                "proposed_actor": best_assignment.get(tid, "HUMAN1"),
                "human_time_s":   round(human_times.get(tid, 0.0), 2),
                "robot_time_s":   round(robot_times.get(tid, 0.0), 2),
                "finish_time_s":  round(
                    final_result["finish_times"].get(tid, 0.0), 2
                ),
                "has_robot_time": bool(robot_times.get(tid)),
                "has_human_time": bool(human_times.get(tid)),
            })

        # Ordenar: robot primero, luego por finish_time
        task_details.sort(
            key=lambda x: (x["proposed_actor"] != "ROBOT", x["finish_time_s"])
        )

        robot_assigned = sum(
            1 for t in task_details if t["proposed_actor"] == "ROBOT"
        )
        human_assigned = sum(
            1 for t in task_details if t["proposed_actor"] == "HUMAN1"
        )

        return {
            "participant_id":      participant_id,
            "total_tasks":         total_tasks,
            "eligible_tasks":      len(eligible),
            "fixed_tasks":         len(fixed),
            "max_robot_tasks":     max_robot,
            "max_human_tasks":     max_human,
            "robot_assigned":      robot_assigned,
            "human_assigned":      human_assigned,
            "estimated_time_s":    final_result["total_time_s"],
            "baseline_time_s":     base_result["total_time_s"],
            "time_saved_s":        round(
                base_result["total_time_s"] - final_result["total_time_s"], 2
            ),
            "tasks_missing_robot_times": [
                t["task_id"] for t in task_details
                if not t["has_robot_time"] and not t["fixed_to_human"]
            ],
            "tasks":               task_details,
        }

    def save_confirmed_assignment(
        self,
        participant_id: str,
        confirmed_tasks: List[Dict[str, Any]],
        log_dir: str = "log_files",
    ) -> str:
        """Guarda la asignación confirmada por el experimentador."""
        path = Path(log_dir) / f"time_assignment_{participant_id}.json"
        data = {
            "participant_id":  participant_id,
            "confirmed_tasks": confirmed_tasks,
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Asignación de tiempo confirmada: {path}")
        except Exception as e:
            logger.error(f"Error guardando asignación de tiempo: {e}")
        return str(path)