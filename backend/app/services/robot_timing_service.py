import json
import logging
import time
from pathlib import Path
from typing import Dict, Optional, Any

logger = logging.getLogger(__name__)

ROBOT_TIMES_FILE = "robot_task_times.json"


class RobotTimingService:
    """
    Guarda y recupera los tiempos reales de ejecución del robot por tarea.
    """

    def __init__(self, times_file: str = ROBOT_TIMES_FILE):
        self._path = Path(times_file)
        self._times: Dict[str, float] = {}
        self._load()

    # ──────────────────────────────────────────
    # Carga y guardado
    # ──────────────────────────────────────────

    def _load(self):
        if not self._path.exists():
            logger.info(f"ℹ️ No hay tiempos del robot guardados en {self._path}")
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._times = data.get("task_times", {})
            logger.info(
                f"✅ Tiempos del robot cargados: {len(self._times)} tareas "
                f"desde {self._path}"
            )
        except Exception as e:
            logger.error(f"Error cargando tiempos del robot: {e}")

    def _save(self):
        try:
            data = {
                "task_times":  self._times,
                "last_updated": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "total_tasks":  len(self._times),
            }
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Tiempos del robot guardados: {self._path}")
        except Exception as e:
            logger.error(f"Error guardando tiempos del robot: {e}")

    # ──────────────────────────────────────────
    # API pública
    # ──────────────────────────────────────────

    def record_task_time(self, task_id: str, duration_s: float):
        """Guarda o actualiza el tiempo de una tarea del robot."""
        self._times[task_id] = round(duration_s, 3)
        self._save()
        logger.info(f"⏱️ Tiempo robot registrado: {task_id} = {duration_s:.3f}s")

    def get_task_time(self, task_id: str) -> Optional[float]:
        """Devuelve el tiempo de una tarea o None si no está medido."""
        return self._times.get(task_id)

    def get_all_times(self) -> Dict[str, float]:
        """Devuelve todos los tiempos guardados."""
        return dict(self._times)

    def has_time(self, task_id: str) -> bool:
        """Comprueba si hay tiempo medido para una tarea."""
        return task_id in self._times

    def get_status(self) -> Dict[str, Any]:
        """Devuelve el estado del servicio."""
        return {
            "total_tasks_timed": len(self._times),
            "file":              str(self._path),
            "file_exists":       self._path.exists(),
            "task_times":        self._times,
        }