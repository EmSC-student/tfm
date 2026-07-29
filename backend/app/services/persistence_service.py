"""
Servicio de persistencia de datos del experimento en CSV.
Actualiza dos archivos al finalizar cada tarea:
  - ergonomics_per_task.csv  → una fila por tarea por participante
  - session_summary.csv      → una fila por bloque/sesión
"""

import csv
import logging
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# ── Columnas de cada CSV ──────────────────────────────────────────────────────

TASK_COLUMNS = [
    "timestamp",
    "participant_id",
    "mode",
    "sequence",
    "task_id",
    "actor",
    "duration_s",
    # REBA por nivel
    "reba_insignificante_s",
    "reba_bajo_s",
    "reba_medio_s",
    "reba_alto_s",
    "reba_muy_alto_s",
    # RULA por nivel
    "rula_aceptable_s",
    "rula_investigar_s",
    "rula_cambiar_pronto_s",
    "rula_cambiar_ya_s",
    # Score ergonómico
    "raw_score",
    "normalized_score",
]

SESSION_COLUMNS = [
    "timestamp",
    "participant_id",
    "mode",
    "sequence",
    "total_duration_s",
    "total_tasks",
    "robot_tasks",
    "human_tasks",
    # Promedios ergonómicos de la sesión
    "avg_reba_insignificante_s",
    "avg_reba_bajo_s",
    "avg_reba_medio_s",
    "avg_reba_alto_s",
    "avg_reba_muy_alto_s",
    "avg_rula_aceptable_s",
    "avg_rula_investigar_s",
    "avg_rula_cambiar_pronto_s",
    "avg_rula_cambiar_ya_s",
    "avg_raw_score",
    "avg_normalized_score",
]


class PersistenceService:
    """
    Escribe los datos del experimento en CSV de forma incremental.
    Thread-safe: usa un lock para evitar escrituras concurrentes.
    """

    def __init__(self, output_dir: str = "experiment_data"):
        self._dir  = Path(output_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

        self._task_file    = self._dir / "ergonomics_per_task.csv"
        self._session_file = self._dir / "session_summary.csv"

        # Buffer de tareas de la sesión actual para calcular resumen
        # {(participant_id, mode, sequence): [task_row, ...]}
        self._session_buffer: Dict[tuple, list] = {}

        # Inicializar cabeceras si los archivos no existen
        self._init_csv(self._task_file,    TASK_COLUMNS)
        self._init_csv(self._session_file, SESSION_COLUMNS)

        logger.info(f"✅ PersistenceService inicializado → {self._dir}")

    # ──────────────────────────────────────────────────────────────────────────
    # API pública
    # ──────────────────────────────────────────────────────────────────────────

    def save_task_result(
        self,
        participant_id: str,
        mode: str,
        sequence: int,
        task_id: str,
        actor: str,
        duration_s: float,
        reba_time_s: Dict[str, float],
        rula_time_s: Dict[str, float],
        raw_score: float = 0.0,
        normalized_score: float = 0.0,
    ) -> None:
        """
        Guarda el resultado ergonómico de una tarea.
        Llamar al finalizar cada tarea humana.
        """
        row = {
            "timestamp":              datetime.now().isoformat(),
            "participant_id":         participant_id,
            "mode":                   mode or "",
            "sequence":               sequence,
            "task_id":                task_id,
            "actor":                  actor,
            "duration_s":             round(duration_s, 3),
            # REBA
            "reba_insignificante_s":  round(reba_time_s.get("Insignificante", 0.0), 3),
            "reba_bajo_s":            round(reba_time_s.get("Bajo",           0.0), 3),
            "reba_medio_s":           round(reba_time_s.get("Medio",          0.0), 3),
            "reba_alto_s":            round(reba_time_s.get("Alto",           0.0), 3),
            "reba_muy_alto_s":        round(reba_time_s.get("Muy alto",       0.0), 3),
            # RULA
            "rula_aceptable_s":       round(rula_time_s.get("Aceptable",      0.0), 3),
            "rula_investigar_s":      round(rula_time_s.get("Investigar",     0.0), 3),
            "rula_cambiar_pronto_s":  round(rula_time_s.get("Cambiar pronto", 0.0), 3),
            "rula_cambiar_ya_s":      round(rula_time_s.get("Cambiar ya",     0.0), 3),
            # Score
            "raw_score":              round(raw_score,        4),
            "normalized_score":       round(normalized_score, 4),
        }

        with self._lock:
            self._append_row(self._task_file, TASK_COLUMNS, row)

            # Acumular en buffer de sesión
            key = (participant_id, mode or "", sequence)
            if key not in self._session_buffer:
                self._session_buffer[key] = []
            self._session_buffer[key].append(row)

        logger.info(
            f"📝 Tarea guardada: {participant_id} / {mode} / seq{sequence} / {task_id}"
        )

    def save_session_summary(
        self,
        participant_id: str,
        mode: str,
        sequence: int,
        total_duration_s: float,
    ) -> None:
        """
        Guarda el resumen de una secuencia completa.
        Llamar al finalizar cada secuencia.
        """
        key  = (participant_id, mode or "", sequence)
        rows = self._session_buffer.get(key, [])

        n = len(rows) if rows else 1

        def avg(field):
            if not rows:
                return 0.0
            return round(sum(r.get(field, 0.0) for r in rows) / n, 4)

        robot_tasks = sum(1 for r in rows if r.get("actor") == "ROBOT")
        human_tasks = sum(1 for r in rows if str(r.get("actor", "")).startswith("HUMAN"))

        summary_row = {
            "timestamp":                datetime.now().isoformat(),
            "participant_id":           participant_id,
            "mode":                     mode or "",
            "sequence":                 sequence,
            "total_duration_s":         round(total_duration_s, 3),
            "total_tasks":              len(rows),
            "robot_tasks":              robot_tasks,
            "human_tasks":              human_tasks,
            "avg_reba_insignificante_s": avg("reba_insignificante_s"),
            "avg_reba_bajo_s":          avg("reba_bajo_s"),
            "avg_reba_medio_s":         avg("reba_medio_s"),
            "avg_reba_alto_s":          avg("reba_alto_s"),
            "avg_reba_muy_alto_s":      avg("reba_muy_alto_s"),
            "avg_rula_aceptable_s":     avg("rula_aceptable_s"),
            "avg_rula_investigar_s":    avg("rula_investigar_s"),
            "avg_rula_cambiar_pronto_s": avg("rula_cambiar_pronto_s"),
            "avg_rula_cambiar_ya_s":    avg("rula_cambiar_ya_s"),
            "avg_raw_score":            avg("raw_score"),
            "avg_normalized_score":     avg("normalized_score"),
        }

        with self._lock:
            self._append_row(self._session_file, SESSION_COLUMNS, summary_row)
            # Limpiar buffer de la secuencia ya guardada
            self._session_buffer.pop(key, None)

        logger.info(
            f"📊 Resumen de secuencia guardado: "
            f"{participant_id} / {mode} / seq{sequence} "
            f"({len(rows)} tareas)"
        )

    def get_task_data(
        self,
        participant_id: Optional[str] = None
    ) -> list:
        """Lee y devuelve las filas del CSV de tareas (opcionalmente filtrado)."""
        return self._read_csv(self._task_file, participant_id)

    def get_session_data(
        self,
        participant_id: Optional[str] = None
    ) -> list:
        """Lee y devuelve las filas del CSV de sesiones (opcionalmente filtrado)."""
        return self._read_csv(self._session_file, participant_id)

    # ──────────────────────────────────────────────────────────────────────────
    # Helpers internos
    # ──────────────────────────────────────────────────────────────────────────

    def _init_csv(self, path: Path, columns: list) -> None:
        """Crea el archivo CSV con cabecera si no existe."""
        if not path.exists():
            try:
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=columns)
                    writer.writeheader()
                logger.info(f"📄 CSV creado: {path}")
            except Exception as e:
                logger.error(f"Error creando CSV {path}: {e}")

    def _append_row(self, path: Path, columns: list, row: dict) -> None:
        """Añade una fila al CSV. Debe llamarse dentro del lock."""
        try:
            with open(path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=columns,
                    extrasaction="ignore",
                )
                writer.writerow(row)
        except Exception as e:
            logger.error(f"Error escribiendo en {path}: {e}")

    def _read_csv(
        self, path: Path, participant_id: Optional[str]
    ) -> list:
        """Lee todas las filas del CSV, opcionalmente filtradas por participante."""
        if not path.exists():
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows   = list(reader)
            if participant_id:
                rows = [r for r in rows if r.get("participant_id") == participant_id]
            return rows
        except Exception as e:
            logger.error(f"Error leyendo {path}: {e}")
            return []