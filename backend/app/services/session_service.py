import logging
import time
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

MODES = {
    "robot_demo":       {"label": "Phase 1 — Robot Demo",        "sequences": 1},
    "practice_human":   {"label": "Phase 2 — Human Practice",    "sequences": 1},
    "practice_collab":  {"label": "Phase 3 — Collab Practice",   "sequences": 1},
    "ergo_measurement":  {"label": "Ergo Measurements",  "sequences": 3},
    "experiment_time":  {"label": "Block A — Time Experiment",   "sequences": 3},
    "experiment_ergo":  {"label": "Block B — Ergo Experiment",   "sequences": 3},
    "experiment_user":  {"label": "Block C — User Experiment",   "sequences": 3},
}

# Para modos de calentamiento de secuencia única: qué secuencia fija ejecutan
FIXED_SEQUENCE_BY_MODE = {
    "practice_human":  2,
    "robot_demo":       1,
    "practice_collab":  3,
}

SEQUENCE_LABELS = {
    1: "Secuencia 1 — Tablero a ras de mesa",
    2: "Secuencia 2 — Tablero alto/lejos",
    3: "Secuencia 3 — Tablero más alto/más lejos",
}


class SessionService:
    """
    Mantiene el estado de la sesión experimental.
    El OrchestrationEngine llama a advance_sequence() cuando
    todas las tareas de una secuencia están completadas.
    """

    def __init__(self, logging_service=None):
        self._logging_service = logging_service
        self._mode:            Optional[str] = None
        self._sequence:        int  = 0       # 0 = no iniciado
        self._block_started:   bool = False
        self._block_finished:  bool = False
        self._start_time:      Optional[float] = None
        self._sequence_times:  Dict[int, float] = {}  # seq -> tiempo inicio
        self._persistence_service = None
        self._sequence_start_time = None
        self._sequence_finished: bool = False

    # ── Getters ──────────────────────────────────────────────

    @property
    def mode(self) -> Optional[str]:
        return self._mode

    @property
    def sequence(self) -> int:
        return self._sequence

    @property
    def block_started(self) -> bool:
        return self._block_started

    @property
    def block_finished(self) -> bool:
        return self._block_finished

    @property
    def max_sequences(self) -> int:
        if not self._mode or self._mode not in MODES:
            return 3
        return MODES[self._mode]["sequences"]

    @property
    def mode_label(self) -> str:
        if not self._mode or self._mode not in MODES:
            return "Sin modo"
        return MODES[self._mode]["label"]

    @property
    def sequence_label(self) -> str:
        return SEQUENCE_LABELS.get(self._sequence, f"Secuencia {self._sequence}")

    
    # ── Control ──────────────────────────────────────────────

    def set_mode(self, mode: str) -> bool:
        """Establece el modo. Solo se puede cambiar si no hay bloque en curso."""
        if self._block_started and not self._block_finished:
            logger.warning(f"No se puede cambiar de modo mientras hay un bloque en curso")
            return False
        if mode not in MODES and mode not in ("not relevant", ""):
            logger.warning(f"Modo desconocido: {mode}")
        self._mode          = mode
        self._sequence      = 0
        self._block_started = False
        self._block_finished = False
        logger.info(f"🎯 Modo establecido: {mode}")
        return True

    def start_block(self) -> bool:
        """
        Inicia el bloque (llamado cuando el experimentador pulsa Start).
        Para modos de secuencia única, arranca directamente en su secuencia fija.
        Para el resto, empieza en la Secuencia 1.
        """
        self._sequence_start_time = time.time()
        if self._block_started and not self._block_finished:
            logger.warning("Bloque ya en curso")
            return False

        fixed_seq = FIXED_SEQUENCE_BY_MODE.get(self._mode)
        start_seq = fixed_seq if fixed_seq is not None else 1

        self._block_started  = True
        self._block_finished = False
        self._sequence       = start_seq
        self._start_time     = time.time()
        self._sequence_times = {start_seq: time.time()}

        self._log_event("block_started", {
            "mode":     self._mode,
            "sequence": self._sequence,
        })
        logger.info(f"▶️ Bloque iniciado — modo={self._mode}, secuencia={start_seq}")
        return True

    def set_participant_id(self, participant_id: str):
        self._participant_id = participant_id

    def clear_sequence_finished(self):
        self._sequence_finished = False
        logger.info("[SESSION] sequence_finished cleared")

    def advance_sequence(self) -> bool:
        """
        Avanza a la siguiente secuencia automáticamente.
        Devuelve True si hay más secuencias, False si el bloque ha terminado.
        """
        if not self._block_started or self._block_finished:
            return False
        
        self._sequence_finished = True
        logger.info(f"[SESSION] sequence_finished=True, sequence={self._sequence}")

        # Guardar resumen de secuencia en CSV
        if self._persistence_service is not None:
            try:
                seq_duration = round(
                    time.time() - (self._sequence_times.get(self._sequence, time.time())), 2
                )
                self._persistence_service.save_session_summary(
                    participant_id   = getattr(self, "_participant_id", "unknown"),
                    mode             = self._mode or "",
                    sequence         = self._sequence,
                    total_duration_s = seq_duration,
                )
            except Exception as e:
                logger.warning(f"No se pudo guardar resumen de secuencia: {e}")

        self._log_event("sequence_completed", {
            "mode":     self._mode,
            "sequence": self._sequence,
            "duration_s": round(
                time.time() - self._sequence_times.get(self._sequence, time.time()), 2
            ),
        })

        next_seq = self._sequence + 1
        if next_seq > self.max_sequences:
            # Bloque completado
            self._block_finished = True
            self._sequence_finished = False
            self._log_event("block_finished", {
                "mode":       self._mode,
                "total_duration_s": round(
                    time.time() - (self._start_time or time.time()), 2
                ),
            })
            logger.info(f"✅ Block completeted — modo={self._mode}")
            return False
        else:
            self._sequence = next_seq
            self._sequence_times[next_seq] = time.time()
            self._log_event("sequence_started", {
                "mode":     self._mode,
                "sequence": self._sequence,
            })
            logger.info(
                f"➡️ Avanzando a secuencia {self._sequence} — modo={self._mode}"
            )
            return True

    def reset(self):
        """Reinicia la sesión completamente."""
        self._mode           = None
        self._sequence       = 0
        self._block_started  = False
        self._block_finished = False
        self._start_time     = None
        self._sequence_times = {}
        logger.info("🔄 Sesión reiniciada")

    # ── Estado para la UI ────────────────────────────────────

    def get_status(self) -> Dict[str, Any]:
        return {
            "mode":           self._mode,
            "mode_label":     self.mode_label,
            "sequence":       self._sequence,
            "sequence_label": self.sequence_label,
            "max_sequences":  self.max_sequences,
            "block_started":  self._block_started,
            "block_finished": self._block_finished,
            "sequence_finished": self._sequence_finished,
        }

    # ── Logging interno ──────────────────────────────────────

    def _log_event(self, event_type: str, details: dict):
        if self._logging_service is None:
            return
        try:
            self._logging_service.log_event(
                event_type=event_type,
                task_name=f"SESSION_{event_type.upper()}",
                actor="ALL",
                details=details,
            )
        except Exception as e:
            logger.warning(f"No se pudo registrar evento de sesión: {e}")