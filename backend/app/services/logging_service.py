import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Tuple
from app.models.log_event import LogEvent

logger = logging.getLogger(__name__)


class LoggingService:
    """Service for persistent event logging with robot command tracking"""

    def __init__(self, participant_service, log_dir: str = "log_files"):
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.events: list[LogEvent] = []
        self.current_participant_id = None
        self.current_log_file = None
        self.participant_service = participant_service
        self.participant_stats: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self.participant_task_durations: Dict[Tuple[str, str], Dict[str, float]] = {}
        self.participant_task_assignment: Dict[Tuple[str, str], Dict[str, str]] = {}
        self.overview_file = self.log_dir / "session_overview.csv"
        logger.info("✅ LoggingService initialized")

    def start_participant_session(self) -> None:
        """Start logging session for participant"""

        self.current_log_file = self.log_dir / f"data_logging.jsonl"
        self.events = []
        self.participant_stats = {}
        self.participant_task_durations = {}
        self.participant_task_assignment = {}
        logger.info(f"📂 Started session for {self.current_participant_id} → {self.current_log_file}")

    def log_user_action(
        self,
        task_name: str,
        details: Dict[str, Any] = None,
    ) -> None:
        """Log user frontend actions (button press, assignment change, etc.)"""
        self.log_event(
            event_type="user_action",
            task_name=task_name,
            details=details or {},
        )

    def log_event(
        self,
        event_type: str,
        task_name: str = None,
        duration_s: float = 0.0,
        actor: str = "N/A",
        details: Dict[str, Any] = None,
    ) -> None:
        """Log a single event and save to file"""
        try:
            event = LogEvent(
                participant=self.participant_service.current_participant,
                event_type=event_type,
                task_name=task_name,
                timestamp=datetime.now(),
                duration_s=duration_s,
                actor=actor,
                details=details or {},
            )
            self.events.append(event)
            self._write_event_to_file(event)
            self._update_participant_stats(event)
            self.write_session_overview()
            logger.info(
                f"📝 Event logged: {event_type} and {task_name} details {details} for participant {self.participant_service.current_participant.participant_id}"
            )
        except Exception as e:
            logger.error(f"❌ Error logging event: {e}", exc_info=True)

    def _write_event_to_file(self, event: LogEvent) -> None:
        """Write single event to JSONL file"""
        if not self.current_log_file:
            return

        try:
            event_dict = {
                "participant_id": event.participant.participant_id,
                "mode": event.participant.participant_mode,
                "event_type": event.event_type,
                "task_name": event.task_name,
                "timestamp": event.timestamp.isoformat(),
                "duration_s": event.duration_s,
                "actor": event.actor,
                "details": event.details,
            }
            with open(self.current_log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(event_dict, ensure_ascii=False) + "\n")
        except IOError as e:
            logger.error(f"❌ Error writing to log file: {e}", exc_info=True)

    def _update_participant_stats(self, event: LogEvent) -> None:
        participant_id = event.participant.participant_id
        mode = event.participant.participant_mode
        key = (participant_id, mode or "")

        stats = self.participant_stats.get(key)
        if not stats:
            stats = {
                "participant_id": participant_id,
                "mode": mode,
                "session_start_ts": event.timestamp,
                "session_end_ts": event.timestamp,
                "session_total_s": 0.0,
                "sum_task_execution_s": 0.0,
                "sum_idle_s": 0.0,
                "sum_assignment_s": 0.0,
                "tasks_total": 0,
                "tasks_robot": 0,
                "tasks_human": 0,
                "n_assignments": 0,
                "n_idle_periods": 0,
                "n_task_completed": 0,
                # Actor-spezifische Summen initialisieren
                "task_exec_ROBOT_s": 0.0,
                "task_exec_HUMAN1_s": 0.0,
                "task_exec_HUMAN2_s": 0.0,
                "idle_ROBOT_s": 0.0,
                "idle_HUMAN1_s": 0.0,
                "idle_HUMAN2_s": 0.0,
            }
            self.participant_stats[key] = stats

        if key not in self.participant_task_durations:
            self.participant_task_durations[key] = {}
        if key not in self.participant_task_assignment:
            self.participant_task_assignment[key] = {}

        if event.event_type == "orchestration_start":
            stats["session_start_ts"] = event.timestamp
        if event.event_type == "orchestration_summary":
            stats["session_end_ts"] = event.timestamp

        etype = event.event_type
        dur = float(event.duration_s or 0.0)
        actor = event.actor if isinstance(event.actor, str) else ""

        if etype == "task_execution":
            stats["sum_task_execution_s"] += dur
            stats["tasks_total"] += 1
            if actor.upper() == "ROBOT":
                stats["tasks_robot"] += 1
                stats["task_exec_ROBOT_s"] += dur
            elif actor.upper() == "HUMAN1":
                stats["tasks_human"] += 1
                stats["task_exec_HUMAN1_s"] += dur
            elif actor.upper() == "HUMAN2":
                stats["tasks_human"] += 1
                stats["task_exec_HUMAN2_s"] += dur
            if event.task_name:
                task_map = self.participant_task_durations[key]
                task_map[event.task_name] = task_map.get(event.task_name, 0.0) + dur

                assign_map = self.participant_task_assignment[key]
                if event.task_name not in assign_map and isinstance(event.actor, str):
                    assign_map[event.task_name] = event.actor

        elif etype == "actor_idle":
            stats["sum_idle_s"] += dur
            stats["n_idle_periods"] += 1
            if actor.upper() == "ROBOT":
                stats["idle_ROBOT_s"] += dur
            elif actor.upper() == "HUMAN1":
                stats["idle_HUMAN1_s"] += dur
            elif actor.upper() == "HUMAN2":
                stats["idle_HUMAN2_s"] += dur
        elif etype == "assignment_timing":
            stats["sum_assignment_s"] += dur
            stats["n_assignments"] += 1
        elif etype == "task_completed":
            stats["n_task_completed"] += 1

        stats["session_total_s"] = (
            stats["session_end_ts"] - stats["session_start_ts"]
        ).total_seconds()

    def write_session_overview(self) -> None:
        """Aktualisiere CSV-Übersicht mit genau einer Zeile pro (participant_id, mode).

        Für jede (participant_id, mode)-Kombination wird eine Zeile geschrieben
        oder aktualisiert. Andere Zeilen bleiben unverändert bestehen.
        """
        if not self.participant_stats:
            return

        all_task_names: set[str] = set()
        for task_map in self.participant_task_durations.values():
            all_task_names.update(task_map.keys())
        sorted_tasks = sorted(all_task_names)

        base_header = (
            "participant_id,mode,session_start_ts,session_end_ts,session_total_s,"  # noqa: E501
            "sum_task_execution_s,sum_idle_s,sum_assignment_s,tasks_total,tasks_robot,tasks_human,"  # noqa: E501
            "n_assignments,n_idle_periods,n_task_completed,"  # noqa: E501
            "task_exec_ROBOT_s,task_exec_HUMAN1_s,task_exec_HUMAN2_s,"  # noqa: E501
            "idle_ROBOT_s,idle_HUMAN1_s,idle_HUMAN2_s"
        )

        task_header_parts = []
        for task_name in sorted_tasks:
            safe_name = str(task_name).replace(" ", "_")
            task_header_parts.append(f"{safe_name}_actor")
            task_header_parts.append(f"{safe_name}_duration_s")
        task_headers = ",".join(task_header_parts)
        header_line = base_header + ("," + task_headers if task_headers else "") + "\n"

        existing_rows: dict[tuple[str, str], list[str]] = {}
        if self.overview_file.exists():
            try:
                with open(self.overview_file, "r", encoding="utf-8") as f:
                    lines = f.readlines()
                if lines:
                    for line in lines[1:]:
                        parts = line.rstrip("\n").split(",")
                        if len(parts) >= 2:
                            key = (parts[0], parts[1])
                            existing_rows[key] = parts
            except IOError:
                existing_rows = {}

        for key, stats in self.participant_stats.items():
            participant_id, mode = key
            session_start_str = stats["session_start_ts"].isoformat()
            session_end_str = stats["session_end_ts"].isoformat()

            base_fields = [
                participant_id,
                (mode or ""),
                session_start_str,
                session_end_str,
                f"{stats['session_total_s']:.3f}",
                f"{stats['sum_task_execution_s']:.3f}",
                f"{stats['sum_idle_s']:.3f}",
                f"{stats['sum_assignment_s']:.3f}",
                str(stats["tasks_total"]),
                str(stats["tasks_robot"]),
                str(stats["tasks_human"]),
                str(stats["n_assignments"]),
                str(stats["n_idle_periods"]),
                str(stats["n_task_completed"]),
                f"{stats['task_exec_ROBOT_s']:.3f}",
                f"{stats['task_exec_HUMAN1_s']:.3f}",
                f"{stats['task_exec_HUMAN2_s']:.3f}",
                f"{stats['idle_ROBOT_s']:.3f}",
                f"{stats['idle_HUMAN1_s']:.3f}",
                f"{stats['idle_HUMAN2_s']:.3f}",
            ]

            task_durations = self.participant_task_durations.get(key, {})
            task_assignments = self.participant_task_assignment.get(key, {})

            task_fields: list[str] = []
            for t in sorted_tasks:
                actor = task_assignments.get(t, "")
                dur = task_durations.get(t, 0.0)
                task_fields.append(actor)            # <taskname>_actor
                task_fields.append(f"{dur:.3f}")    # <taskname>_duration_s

            row = base_fields + task_fields
            existing_rows[key] = row

        try:
            with open(self.overview_file, "w", encoding="utf-8") as f:
                f.write(header_line)
                for key in sorted(existing_rows.keys()):
                    f.write(",".join(existing_rows[key]) + "\n")

            logger.info(f"📊 Session overview updated in {self.overview_file}")
        except IOError as e:
            logger.error(f"❌ Error writing session overview: {e}", exc_info=True)

    def get_participant_events(self, participant_id: str) -> list[LogEvent]:
        """Get all events for a participant"""
        return [e for e in self.events if e.participant == participant_id]

    def save_session_summary(self) -> Dict[str, Any]:
        """Save summary of current session"""
        if not self.participant_service.current_participant.participant or not self.current_log_file:
            return {"error": "No active session"}

        summary = {
            "participant_id": self.participant_service.current_participant.participant,
            "total_events": len(self.events),
            "event_types": self._count_event_types(),
            "user_actions": len([e for e in self.events if e.event_type == "user_action"]),
            "robot_commands": len([e for e in self.events if e.event_type == "robot_command"]),
            "session_file": str(self.current_log_file),
            "saved_at": datetime.now().isoformat(),
        }

        summary_file = self.log_dir / f"summary_{self.participant_service.current_participant.participant}.json"
        try:
            with open(summary_file, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Session summary saved → {summary_file}")
        except IOError as e:
            logger.error(f"❌ Error saving session summary: {e}", exc_info=True)

        return summary

    def _count_event_types(self) -> Dict[str, int]:
        """Count events by type"""
        counts = {}
        for event in self.events:
            counts[event.event_type] = counts.get(event.event_type, 0) + 1
        return counts

    def log_ergonomics_summary(
        self,
        task_name: str,
        elapsed_s: float,
        reba_time_s: dict,
        rula_time_s: dict,
    ) -> None:
        """
        Guarda el resumen de tiempos ergonómicos de una tarea.
        Se llama automáticamente cuando el usuario pulsa 'Finalizar tarea'.
        """
        self.log_event(
            event_type="ergonomics_task_summary",
            task_name=task_name,
            duration_s=elapsed_s,
            actor="HUMAN1",
            details={
                "reba_time_s": reba_time_s,
                "rula_time_s": rula_time_s,
            },
        )
    
    def clear_events(self) -> None:
        """Clear in-memory events (files stay)"""
        self.events = []
        self.participant_stats = {}
        self.participant_task_durations = {}
        self.participant_task_assignment = {}
        logger.info("🔄 In-memory events cleared")
