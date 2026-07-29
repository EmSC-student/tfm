import logging
import threading
import time
import json
import csv
import io
from typing import List, Dict, Any, Optional
import os

from app.services.logging_service import LoggingService
from app.services.robot_service import RobotService
from app.models.task import OrchestrationTask
from app.models.board import WorkpieceBoard
from app.services.human_handler import HumanTaskHandler
from app.services.robot_executor import RobotCommandExecutor, RotationManager

logger = logging.getLogger(__name__)
STATE_FILE = "orchestration_state.json"
STATUS_FILE = "orchestration_status.json"
DEFINITION_FILE = "orchestration_definition.json"

# Pares de tareas que siempre van al mismo actor
TASK_PACKS = [
    ("Weight-B-base1",  "Screw-W1"),
    ("Weight-S-base1",  "Screw-W2"),
    ("Weight-B-base2",  "Screw-W12"),
    ("Weight-S-base2",  "Screw-W22"),
    ("Weight-B-base3",  "Screw-W13"),
    ("Weight-M-base3",  "Screw-W23"),
]

# Si la tarea A va al humano, la tarea B también debe ir al humano (pero no al revés)
UNIDIRECTIONAL_HUMAN_CONSTRAINTS = [
    ("Cilinder base1",  "Cilinder1"),
    ("Cilinder base2",  "Cilinder2"),
    ("Cilinder base3",  "Cilinder3"),
]

def parse_csv_boards(csv_content: str) -> Dict[str, Dict[str, Any]]:
    """Parse boards from CSV content"""
    reader = csv.DictReader(io.StringIO(csv_content))
    boards = {}

    for row in reader:
        board_name = row.pop('board_name')

        numeric_fields = [
            'origin_x', 'origin_y', 'origin_z',
            'origin_rx', 'origin_ry', 'origin_rz',
            'spacing_m', 'spacing_x_m', 'spacing_y_m'
        ]
        for field in numeric_fields:
            val = row.get(field, "")
            if val and str(val).strip():
                try:
                    row[field] = float(str(val).strip())
                except ValueError:
                    logger.warning(f"Could not convert {field}={val} to float")
                    row[field] = None
            else:
                row[field] = None

        origin_pose_robot = [
            row.get('origin_x') or 0.0,
            row.get('origin_y') or 0.0,
            row.get('origin_z') or 0.0,
            row.get('origin_rx') or 0.0,
            row.get('origin_ry') or 0.0,
            row.get('origin_rz') or 0.0,
        ]

        boards[board_name] = {
            'origin_pose_robot': origin_pose_robot,
            'spacing_m':   row.get('spacing_m')   or 0.04,
            'spacing_x_m': row.get('spacing_x_m'),
            'spacing_y_m': row.get('spacing_y_m'),
        }

    return boards


def parse_csv_tasks(csv_content: str) -> List[Dict[str, Any]]:
    """Parse tasks from CSV content"""
    reader = csv.DictReader(io.StringIO(csv_content))
    tasks = []

    for row in reader:
        # Parse JSON fields (pick_rotation, place_rotation)
        if row.get('pick_rotation'):
            try:
                row['pick_rotation'] = json.loads(row['pick_rotation'])
            except json.JSONDecodeError:
                row['pick_rotation'] = []

        if row.get('place_rotation'):
            try:
                row['place_rotation'] = json.loads(row['place_rotation'])
            except json.JSONDecodeError:
                row['place_rotation'] = []

        # Parse dependencies
        if row.get('dependencies'):
            try:
                row['dependencies'] = json.loads(row['dependencies'])
            except json.JSONDecodeError:
                row['dependencies'] = []
        else:
            row['dependencies'] = []

        # Numeric fields
        numeric_fields = ['pick_gripper', 'pick_grid_x', 'pick_grid_y', 'pick_height_m',
                          'place_gripper', 'place_grid_x', 'place_grid_y', 'place_height_m',
                          'pick_approach_distance_m', 'place_approach_distance_m']

        for field in numeric_fields:
            value = row.get(field)
            if value and str(value).strip():  # Konvertiere zu String zuerst
                try:
                    row[field] = float(value)
                except ValueError:
                    logger.warning(f"Could not convert {field}={value} to float, using 0.0")
                    row[field] = 0.0
            else:
                row[field] = 0.0

        # Normalize fixed_to_human (optional column)
        raw_fixed = row.get('fixed_to_human')
        if raw_fixed is None:
            row['fixed_to_human'] = False
        else:
            s = str(raw_fixed).strip().lower()
            # accept common truthy strings/values
            row['fixed_to_human'] = s in ("1", "true", "yes", "y", "t")

        # Instruction image (optional column)
        img_raw = row.get('instruction_image')
        row['instruction_image'] = img_raw.strip() if isinstance(img_raw, str) and img_raw.strip() else None

        # Piece image (optional column)
        piece_raw = row.get('piece_image')
        row['piece_image'] = piece_raw.strip() if isinstance(piece_raw, str) and piece_raw.strip() else None

        # Part name (optional column)
        part_raw = row.get('part')
        row['part'] = part_raw.strip() if isinstance(part_raw, str) and part_raw.strip() else None

        tasks.append(row)
        # Filtrar tareas sin task_id válido
        tasks = [t for t in tasks if t.get("task_id") and str(t["task_id"]).strip()]

    return tasks

def write_definition_snapshot(definition: Dict[str, Any]) -> None:
    try:
        with open(DEFINITION_FILE, "w", encoding="utf-8") as f:
            json.dump(definition, f, indent=2)
        logger.info(f"Definition snapshot written: {DEFINITION_FILE}")
    except Exception as e:
        logger.error(f"Failed to write definition snapshot: {e}")


class OrchestrationEngine:
    
    """Main orchestration engine with crash recovery"""

    def __init__(self, robot_service: RobotService, logging_service: LoggingService):
        self.tasks: Dict[str, OrchestrationTask] = {}
        self.robot_service = robot_service
        robot_service.set_engine(self)
        self.logging_service = logging_service
        self.rot_mgr = RotationManager()
        self.human_handler = HumanTaskHandler()
        self.human_handler.set_engine(self)
        self.robot_executor = RobotCommandExecutor(robot_service, self.rot_mgr, self.human_handler, self,
                                                   self.logging_service)
        self.boards: Dict[str, WorkpieceBoard] = {}
        self.threads: List[threading.Thread] = []
        self.threads_lock = threading.Lock()
        self.running = False
        self.paused = False
        self.pause_lock = threading.Lock()
        self.max_workers = 3
        self.crash_lock = threading.Lock()
        self.crashed_task: Optional[str] = None
        self.instruction_image_base_path = "/static/instructions"
        self.piece_image_base_path = "/static/pieces"
        self.stop_event = threading.Event()
        self.run_start_time: Optional[float] = None
        self.execution_start_time: Optional[float] = None
        self.human_busy: Dict[str, bool] = {}
        self.robot_busy: bool = False
        self.assignment_in_progress: bool = False
        self.assignment_start_time: Optional[float] = None
        self.assignment_duration_s: Optional[float] = None
        self.actor_last_finish_time: Dict[str, float] = {}
        self.actor_last_assignment_time: Dict[str, float] = {}
        self.actor_idle_accumulator_s: Dict[str, float] = {}
        self.actor_last_finished_task_id: Dict[str, str] = {}
        self.actor_last_assigned_task_id: Dict[str, str] = {}
        self.actor_all_tasks_completed_time: Dict[str, float] = {}
        self.orchestration_end_time: Optional[float] = None
        self.global_idle_start_time: Optional[float] = None
        self.session_service = None  # se inyecta desde main.py
    
    
    
    def update_task_actors_for_mode(self, mode: str) -> Dict[str, Any]:
        """
        Reasigna actores según el modo seleccionado.
        """
        norm_mode = (mode or "").strip().lower()
        changed = 0

        # ── Para experiment_time: calcular propuesta de camino crítico y aplicarla ──
        if norm_mode == "experiment_time":
            try:
                from app.services.time_allocation_service import TimeAllocationService
                from app.services.robot_timing_service import RobotTimingService
                from app.services.mtm_service import get_mtm_times_for_tasks

                tasks_overview = self.get_all_tasks()
                tasks = tasks_overview.get("tasks", [])
                task_ids = [t["task_id"] for t in tasks]

                human_times = get_mtm_times_for_tasks(task_ids)
                timing_svc = RobotTimingService()
                robot_times = timing_svc.get_all_times()

                time_svc = TimeAllocationService()
                proposal = time_svc.propose_assignment(
                    tasks=tasks,
                    human_times=human_times,
                    robot_times=robot_times,
                    participant_id="",
                )

                # Aplicar TODOS los actores propuestos primero
                with self.threads_lock:
                    for t in proposal.get("tasks", []):
                        tid = t.get("task_id", "")
                        actor = t.get("proposed_actor", "HUMAN1")
                        if tid in self.tasks:
                            if self.tasks[tid].actor != actor:
                                self.tasks[tid].actor = actor
                                changed += 1

                # Luego restricciones una sola vez
                self.apply_pack_constraints()
                self.apply_unidirectional_constraints()

            except Exception as e:
                logger.error(f"[ORC] Failed to compute time assignment for mode: {e}")

        else:
            # ── Resto de modos (sin cambios respecto a lo que tenías) ──
            with self.threads_lock:
                for tid, task in self.tasks.items():
                    payload = task.payload if isinstance(task.payload, dict) else {}
                    fixed_to_human = bool(payload.get("fixed_to_human", False))

                    if fixed_to_human:
                        target = "HUMAN1"
                    elif norm_mode == "robot_demo":
                        target = "ROBOT"
                    elif norm_mode in ("practice_human", "ergo_measurement"):
                        target = "HUMAN1"
                    elif norm_mode == "practice_collab":
                        continue
                    elif norm_mode == "experiment_ergo":
                        # El experimentador confirma manualmente con el panel de propuesta
                        continue
                    elif norm_mode == "experiment_user":
                        # El participante elige; resetear a HUMAN1 como punto de partida
                        target = "HUMAN1"
                    else:
                        continue

                    if task.actor != target:
                        task.actor = target
                        changed += 1

            self.apply_pack_constraints()

        try:
            self.write_status_snapshot()
        except Exception as e:
            logger.warning(f"[ORC] Failed to write snapshot after mode apply: {e}")

        logger.info(f"[ORC] Mode '{mode}' applied: {changed} tasks reassigned")
        return {"mode": mode, "changed": changed}
    
    # --- Mode-based task actor reassignment ---
    def _is_robot_eligible(self, task: OrchestrationTask) -> bool:
        """Return True if task can be executed by robot in training-2 mode.
        """
        payload = task.payload if isinstance(task.payload, dict) else {}
        fixed_to_human = bool(payload.get("fixed_to_human", False))
        return not fixed_to_human

    def _get_desired_actor_for_mode(self, mode: str, task: OrchestrationTask) -> Optional[str]:
        if task.is_completed() or task.status not in ("PENDING", None):
            return None

        norm_mode = (mode or "").strip().lower()
        if norm_mode in ("training-human", "training-group", "group decision", "individual decision"):
            return "HUMAN1"
        if norm_mode == "training-robot":
            if self._is_robot_eligible(task):
                return "ROBOT"
            else:
                return "HUMAN1"
            return None
        return None

    # --- Assignment-Timing API ---
    def start_assignment_timing(self) -> Dict[str, Any]:
        now = time.time()
        if self.assignment_in_progress:
            return {
                "status": "already_running",
                "started_at": self.assignment_start_time,
                "duration_s": None,
            }
        self.assignment_in_progress = True
        self.assignment_start_time = now
        self.assignment_duration_s = None

        if self.run_start_time is None:
            self.run_start_time = now
            logger.info("[ORC] 🕒 Session started (assignment phase)")

        logger.info("[ORC] Assignment timing started")
        try:
            self.logging_service.log_event(
                event_type="assignment_timing_start",
                task_name="ASSIGNMENT",
                actor="ALL",
                details={"started_at": now},
            )
        except Exception as e:
            logger.warning(f"[ORC] Failed to log assignment_timing_start: {e}")
        try:
            self.write_status_snapshot()
        except Exception:
            pass
        return {"status": "started", "started_at": now}

    def stop_assignment_timing(self) -> Dict[str, Any]:
        if not self.assignment_in_progress or self.assignment_start_time is None:
            return {"status": "not_running", "duration_s": self.assignment_duration_s}
        now = time.time()
        self.assignment_in_progress = False
        self.assignment_duration_s = now - self.assignment_start_time
        logger.info(
            f"[ORC] Assignment timing stopped – duration: {self.assignment_duration_s:.2f}s"
        )
        try:
            self.logging_service.log_event(
                event_type="assignment_timing",
                task_name="ASSIGNMENT",
                duration_s=self.assignment_duration_s,
                actor="ALL",
                details={
                    "started_at": self.assignment_start_time,
                    "stopped_at": now,
                },
            )
        except Exception as e:
            logger.warning(f"[ORC] Failed to log assignment_timing: {e}")
        try:
            self.write_status_snapshot()
        except Exception:
            pass
        return {
            "status": "stopped",
            "started_at": self.assignment_start_time,
            "stopped_at": now,
            "duration_s": self.assignment_duration_s,
        }

    def get_assignment_timing(self) -> Dict[str, Any]:
        if self.assignment_in_progress and self.assignment_start_time is not None:
            now = time.time()
            current_duration = now - self.assignment_start_time
            return {
                "in_progress": True,
                "started_at": self.assignment_start_time,
                "current_duration_s": current_duration,
            }

        return {
            "in_progress": False,
            "started_at": self.assignment_start_time,
            "duration_s": self.assignment_duration_s,
        }

    # --- Crash handling ---
    def set_crashed_task(self, task_id: str) -> None:
        with self.crash_lock:
            self.crashed_task = task_id
        logger.warning(f"⚠️ Task {task_id} marked as crashed")

    def get_crashed_task(self) -> Optional[str]:
        with self.crash_lock:
            return self.crashed_task

    def clear_crashed_task(self) -> None:
        with self.crash_lock:
            self.crashed_task = None

    # --- Pause/Resume ---
    def pause(self) -> Dict[str, str]:
        """Pause orchestration"""
        with self.pause_lock:
            self.paused = True
        logger.info("⏸️ Orchestration paused")
        return {"status": "paused"}

    def resume(self) -> Dict[str, str]:
        """Resume orchestration"""
        with self.pause_lock:
            self.paused = False
        logger.info("▶️ Orchestration resumed")
        return {"status": "resumed"}

    def is_paused(self) -> bool:
        """Check if paused"""
        with self.pause_lock:
            return self.paused

    def load_tasks_from_csv(self, tasks_csv: str, boards_csv: str) -> None:
        """Load tasks and boards from CSV content"""
        try:
            tasks = parse_csv_tasks(tasks_csv)
            boards = parse_csv_boards(boards_csv)

            # Convert to JSON format and load
            payload = {"tasks": tasks, "boards": boards}
            self.load_tasks_from_json(payload)

            logger.info(f"✅ Loaded {len(tasks)} tasks and {len(boards)} boards from CSV")
        except Exception as e:
            logger.error(f"❌ Error loading tasks from CSV: {e}")
            raise

    def load_tasks_from_json(self, json_data: Dict[str, Any]) -> None:
        """Load tasks from JSON"""
        try:
            # Load boards
            boards_data = json_data.get("boards", {})
            for name, board_data in boards_data.items():
                self.boards[name] = WorkpieceBoard(
                    origin_pose_robot=board_data["origin_pose_robot"],
                    spacing_m=board_data.get("spacing_m", 0.04),
                    spacing_x_m=board_data.get("spacing_x_m"),
                    spacing_y_m=board_data.get("spacing_y_m"),
                )
                logger.info(f"✅ Loaded board: {name}")

            # Load tasks
            tasks_data = json_data.get("tasks", [])
            for idx, task_node in enumerate(tasks_data):
                # ensure stable ordering info for diagnostics ("next task")
                if isinstance(task_node, dict) and "task_index" not in task_node:
                    task_node["task_index"] = idx

                task = OrchestrationTask(
                    task_id=task_node["task_id"],
                    description=task_node.get("description", ""),
                    actor=task_node.get("actor", "ROBOT"),
                    dependencies=task_node.get("dependencies", []),
                    payload=task_node
                )
                self.tasks[task.task_id] = task
                logger.info(f"✅ Loaded task: {task.task_id} ({task.actor})")

            logger.info(f"✅ Loaded {len(self.tasks)} tasks, {len(self.boards)} boards")

            try:
                write_definition_snapshot({
                    "tasks": tasks_data,
                    "boards": boards_data
                })
            except Exception as e:
                logger.warning(f"⚠️ Could not write definition snapshot: {e}")

            try:
                restored_status = self.load_status_snapshot_on_start()
                if restored_status > 0:
                    logger.info(f"♻️ Restored task status for {restored_status} tasks from {STATUS_FILE}")
            except Exception as e:
                logger.warning(f"⚠️ Could not restore status snapshot: {e}")

            try:
                restored_steps = self.load_persisted_state()
                if restored_steps > 0:
                    logger.info(f"♻️ Restored step state for {restored_steps} tasks from {STATE_FILE}")
            except Exception as e:
                logger.warning(f"⚠️ Could not restore persisted step state: {e}")
        except Exception as e:
            logger.error(f"❌ Error loading tasks: {e}")
            raise

    def apply_pack_constraints(self) -> int:
        """
        Asegura que las tareas en pack tengan el mismo actor.
        Si cualquiera de las dos es ROBOT, ambas pasan a ROBOT.
        Solo si ambas son HUMAN1 se quedan en HUMAN1.
        """
        changed = 0
        with self.threads_lock:
            for task_a_id, task_b_id in TASK_PACKS:
                task_a = self.tasks.get(task_a_id)
                task_b = self.tasks.get(task_b_id)
                if not task_a or not task_b:
                    continue
                if task_a.actor != task_b.actor:
                    # Prioriza ROBOT sobre HUMAN1
                    target = "ROBOT" if (task_a.actor == "ROBOT" or task_b.actor == "ROBOT") else task_a.actor
                    if task_a.actor != target:
                        task_a.actor = target
                        changed += 1
                        logger.info(f"[ORC] Pack constraint: {task_a_id} actor → {target}")
                    if task_b.actor != target:
                        task_b.actor = target
                        changed += 1
                        logger.info(f"[ORC] Pack constraint: {task_b_id} actor → {target}")
        if changed:
            try:
                self.write_status_snapshot()
            except Exception as e:
                logger.warning(f"[ORC] Failed to write snapshot after pack constraints: {e}")
        return changed

    

    def apply_unidirectional_constraints(self) -> int:
        """
        Si Base-X va al humano, Hammer-X también debe ir al humano.
        La restricción no aplica al revés.
        Devuelve el número de tareas cambiadas.
        """
        changed = 0
        for task_a_id, task_b_id in UNIDIRECTIONAL_HUMAN_CONSTRAINTS:
            task_a = self.tasks.get(task_a_id)
            task_b = self.tasks.get(task_b_id)
            if not task_a or not task_b:
                continue
            if task_a.actor == "HUMAN1" and task_b.actor != "HUMAN1":
                task_b.actor = "HUMAN1"
                changed += 1
                logger.info(
                    f"[ORC] Unidirectional constraint: {task_b_id} → HUMAN1 "
                    f"(forced by {task_a_id})"
                )
        if changed:
            try:
                self.write_status_snapshot()
            except Exception as e:
                logger.warning(f"[ORC] Failed to write snapshot after unidirectional constraints: {e}")
        return changed

    def load_persisted_state(self) -> int:
        if not os.path.exists(STATE_FILE):
            return 0
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    return 0
                state = json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning(f"State file corrupted ({STATE_FILE}): {e}, skipping restore")
            return 0
        except Exception as e:
            logger.warning(f"Failed to read {STATE_FILE}: {e}")
            return 0

        applied = 0
        for tid, tstate in state.items():
            task = self.tasks.get(tid)
            if not task:
                continue
            try:
                task.completed_steps = list(tstate.get("completed_steps", []))
                if isinstance(task.payload, dict):
                    task.payload["last_safe_pose"] = tstate.get("last_safe_pose")
                    task.payload["gripper_state"] = tstate.get("gripper_state")
                applied += 1
            except Exception as e:
                logger.warning(f"Failed to apply persisted state for {tid}: {e}")
        return applied

    def load_persisted_on_start(self) -> Dict[str, int]:
        restored = {"status": 0, "steps": 0}
        try:
            restored["status"] = self.load_status_snapshot_on_start()
            if restored["status"] > 0:
                logger.info(f"♻️ Restored task status for {restored['status']} tasks from {STATUS_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Could not restore status snapshot: {e}")
        try:
            restored["steps"] = self.load_persisted_state()
            if restored["steps"] > 0:
                logger.info(f"♻️ Restored step state for {restored['steps']} tasks from {STATE_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Could not restore persisted step state: {e}")
        return restored

    # --- Task management ---
    def runnable_tasks(self) -> List[OrchestrationTask]:
        active = self.get_active_tasks_for_sequence(
            self.session_service.sequence if self.session_service else 0
        )
        runnable = []
        for task in active.values():
            if task.is_completed() or task.status in ("RUNNING", "WAITING_FOR_RECOVERY"):
                continue
            deps = task.dependencies
            if not deps:
                runnable.append(task)
                continue
            all_deps_completed = all(
                self.tasks[dep_id].is_completed()
                for dep_id in deps if dep_id in self.tasks
            )
            if all_deps_completed:
                runnable.append(task)
        return runnable

    def dispatch_task(self, task: OrchestrationTask):
        """Dispatch a task (human or robot)"""

        actor = task.actor
        now = time.time()
        last_finish = self.actor_last_finish_time.get(actor)
        if last_finish is not None:
            idle = max(0.0, now - last_finish)
            self.actor_idle_accumulator_s[actor] = self.actor_idle_accumulator_s.get(actor, 0.0) + idle
            try:
                self.logging_service.log_event(
                    event_type="actor_idle",
                    task_name=task.task_id,
                    duration_s=idle,
                    actor=actor,
                    details={
                        "from_task": self.actor_last_finished_task_id.get(actor),
                        "to_task": task.task_id,
                        "idle_start_ts": last_finish,
                        "idle_end_ts": now,
                        "cumulative_idle_before_s": self.actor_idle_accumulator_s.get(actor, 0.0) - idle,
                    },
                )
            except Exception:
                logger.debug("[ORC] Failed to log actor_idle event", exc_info=True)

        self.actor_last_assignment_time[actor] = now
        self.actor_last_assigned_task_id[actor] = task.task_id
        try:
            self.logging_service.log_event(
                event_type="task_assigned",
                task_name=task.task_id,
                actor=actor,
                details={
                    "description": task.description,
                    "dependencies": list(task.dependencies or []),
                    "assignment_ts": now,
                },
            )
        except Exception:
            logger.debug("[ORC] Failed to log task_assigned event", exc_info=True)

        def robot_worker():
            start_time: Optional[float] = None
            try:
                if self.get_crashed_task() is not None:
                    logger.warning(f"[ORC] Robot crashed - Task {task.task_id} waiting for recovery")
                    task.status = "WAITING_FOR_RECOVERY"
                    while self.get_crashed_task() is not None:
                        time.sleep(0.5)
                    logger.info(f"[ORC] Robot recovered - Task {task.task_id} resumes")

                start_time = time.time()
                try:
                    self.logging_service.log_event(
                        event_type="robot_task_started",
                        task_name=task.task_id,
                        actor="ROBOT",
                        details={"status": task.get_status()}
                    )
                except Exception as e:
                    logger.warning(f"[ORC] Failed to log robot_task_started for {task.task_id}: {e}")

                task.set_running()
                success = self.robot_executor.execute_robot_task(task, self.boards)
                if success:
                    # Registrar tiempo del robot automáticamente
                    if self.session_service is not None and start_time is not None:
                        if self.session_service.mode == "robot_demo":
                            duration = time.time() - start_time
                            try:
                                from main import robot_timing_service
                                robot_timing_service.record_task_time(task.task_id, duration)
                            except Exception as e:
                                logger.debug(f"No se pudo registrar tiempo robot: {e}")
                    task.mark_completed()
                    finish_ts = time.time()
                    self.actor_last_finish_time[actor] = finish_ts
                    self.actor_last_finished_task_id[actor] = task.task_id
                    self._update_actor_all_tasks_completed(actor, finish_ts)
                    try:
                        self.write_status_snapshot()
                    except Exception as e:
                        logger.warning(f"[ORC] Failed to write status snapshot: {e}")
                else:
                    logger.error(f"[ORC] Task {task.task_id} failed execution.")
            except Exception as e:
                logger.error(f"[ORC] Robot task exception {task.task_id}: {e}", exc_info=True)
                self.set_crashed_task(task.task_id)
                task.status = "CRASHED"
            finally:
                if start_time is not None:
                    duration = time.time() - start_time
                    self.logging_service.log_event(
                        event_type="task_execution",
                        task_name=task.task_id,
                        duration_s=duration,
                        actor="ROBOT",
                        details={"status": task.get_status()}
                    )
                    try:
                        self.logging_service.log_event(
                            event_type="task_completed",
                            task_name=task.task_id,
                            actor="ROBOT",
                            details={"status": task.get_status(), "completion_ts": time.time()},
                        )
                    except Exception:
                        logger.debug("[ORC] Failed to log task_completed for robot task", exc_info=True)
                # Roboter wieder freigeben
                self.robot_busy = False

        def human_worker():
            start_time: Optional[float] = None
            try:
                task.set_running()
                self.human_handler.request_confirmation(
                    task.task_id,
                    task.description,
                    task.actor,
                    instruction_image=task.payload.get("instruction_image"),
                    piece_image=task.payload.get("piece_image")
                )

                try:
                    self.logging_service.log_event(
                        event_type="human_task_started",
                        task_name=task.task_id,
                        actor=task.actor,
                        details={"status": task.get_status()}
                    )
                except Exception as e:
                    logger.warning(
                        f"[ORC] Failed to log human_task_started for {task.task_id}: {e}"
                    )

                start_time = time.time()

                timeout = 3000
                wait_start = time.time()
                while not self.human_handler.is_task_confirmed(task.task_id):
                    if time.time() - wait_start > timeout:
                        logger.warning(
                            f"[ORC] Human task {task.task_id} confirmation timeout"
                        )
                        break
                    time.sleep(0.05)

                task.mark_completed()
                finish_ts = time.time()
                self.actor_last_finish_time[actor] = finish_ts
                self.actor_last_finished_task_id[actor] = task.task_id
                self._update_actor_all_tasks_completed(actor, finish_ts)
                try:
                    self.write_status_snapshot()
                except Exception as e:
                    logger.warning(f"[ORC] Failed to write status snapshot: {e}")
                logger.info(f"[ORC] Human task {task.task_id} completed")

            except Exception as e:
                logger.error(f"[ORC] Exception in human task {task.task_id}: {e}")
                task.mark_completed()
                try:
                    self.write_status_snapshot()
                except Exception:
                    pass

            finally:
                if start_time is not None:
                    duration = time.time() - start_time
                    self.logging_service.log_event(
                        event_type="task_execution",
                        task_name=task.task_id,
                        duration_s=duration,
                        actor=task.actor,
                        details={"status": task.get_status()}
                    )
                    try:
                        self.logging_service.log_event(
                            event_type="task_completed",
                            task_name=task.task_id,
                            actor=task.actor,
                            details={"status": task.get_status(), "completion_ts": time.time()},
                        )
                    except Exception:
                        logger.debug("[ORC] Failed to log task_completed for human task", exc_info=True)

                if task.actor.startswith("HUMAN"):
                    self.human_busy[task.actor] = False

        with self.threads_lock:
            self.threads = [t for t in self.threads if t.is_alive()]

            if task.actor.startswith("HUMAN"):
                busy = self.human_busy.get(task.actor, False)
                if busy:
                    logger.debug(f"[ORC] Not dispatching {task.task_id} for {task.actor} – human is busy")
                    return
                self.human_busy[task.actor] = True

            if task.actor.startswith("ROBOT"):
                if self.robot_busy:
                    logger.debug(f"[ORC] Not dispatching {task.task_id} – robot is busy")
                    return
                self.robot_busy = True

            th = threading.Thread(
                target=human_worker if task.actor.startswith("HUMAN") else robot_worker,
                name=f"{'Human' if task.actor.startswith('HUMAN') else 'Robot'}Task-{task.task_id}",
                daemon=True
            )
            self.threads.append(th)
            th.start()

    def get_active_tasks_for_sequence(self, sequence: int) -> Dict[str, OrchestrationTask]:
        """
        Devuelve solo las tareas correspondientes a la secuencia actual
        basándose en el campo 'part' del payload.
        Assembly-seq1 → secuencia 1, Assembly-seq2 → secuencia 2, etc.
        Si no hay session_service o sequence es 0, devuelve todas.
        """
        if self.session_service is None or self.session_service.sequence == 0:
            return self.tasks

        seq_part = f"Assembly-seq{sequence}"
        filtered = {
            tid: task for tid, task in self.tasks.items()
            if (task.payload or {}).get("part", "") == seq_part
        }

        if not filtered:
            logger.warning(
                f"[ORC] No se encontraron tareas para '{seq_part}' — "
                f"se usarán todas las tareas"
            )
            return self.tasks

        logger.info(
            f"[ORC] Secuencia {sequence}: {len(filtered)} tareas activas "
            f"de {len(self.tasks)} totales (part={seq_part})"
        )
        return filtered
    
    def start(self):
        """Start orchestration loop"""
        try:
            created = self.ensure_tasks_loaded_on_start()
            if created == 0 and not self.tasks:
                logger.warning("[ORC] Keine Tasks geladen – Start wird abgebrochen")
                return
        except Exception as e:
            logger.warning(f"[ORC] Preload on start failed: {e}")

        with self.threads_lock:
            self.threads = [t for t in self.threads if t.is_alive()]
            loop_alive = any(th.name == "OrchestrationLoop" and th.is_alive() for th in self.threads)
            if loop_alive:
                logger.info("[ORC] OrchestrationLoop bereits aktiv")
                return

        self.running = True
  
        def orchestration_loop():
            try:
                orchestration_started = False
                while not self.all_completed() and self.running and not self.stop_event.is_set():
                    if not orchestration_started:
                        orchestration_started = True
                        if self.run_start_time is None:
                            self.run_start_time = time.time() 
                        if self.execution_start_time is None:
                            self.execution_start_time = time.time()
                        self.actor_last_finish_time["ROBOT"] = self.execution_start_time
                        self.actor_last_finish_time["HUMAN1"] = self.execution_start_time
                        self.actor_last_finished_task_id["ROBOT"] = "Execution Start"
                        self.actor_last_finished_task_id["HUMAN1"] = "Execution Start"

                        try:
                            assignments = [
                                {"task_id": t.task_id, "actor": t.actor}
                                for t in self.tasks.values()
                            ]
                            actor_counts: Dict[str, int] = {}
                            for a in assignments:
                                actor = a.get("actor") or "UNKNOWN"
                                actor_counts[actor] = actor_counts.get(actor, 0) + 1

                            self.logging_service.log_event(
                                event_type="orchestration_start",
                                task_name="ORCHESTRATION_START",
                                actor="ALL",
                                details={
                                    "assignments": assignments,
                                    "actor_counts": actor_counts,
                                    "total_tasks": len(self.tasks),
                                    "robot_tasks": actor_counts.get("ROBOT", 0),
                                    "human1_tasks": actor_counts.get("HUMAN1", 0),
                                },
                            )
                        except Exception as e:
                            logger.warning(f"[ORC] Failed to log orchestration_start: {e}")

                    if self.is_paused():
                        logger.info("[ORC] Waiting for resume...")
                        time.sleep(1)
                        continue

                    runnable = self.runnable_tasks()

                    robot_tasks = [t for t in runnable if t.actor.startswith("ROBOT")]
                    robot_tasks.sort(key=lambda x: x.payload.get("task_index", 0))

                    human_tasks_by_actor: Dict[str, List[OrchestrationTask]] = {}
                    for t in runnable:
                        if t.actor.startswith("HUMAN"):
                            human_tasks_by_actor.setdefault(t.actor, []).append(t)

                    prioritized_human_tasks: List[OrchestrationTask] = []
                    for actor_id, tasks_for_actor in human_tasks_by_actor.items():
                        tasks_for_actor.sort(key=lambda x: x.payload.get("task_index", 0))
                        prioritized_human_tasks.append(tasks_for_actor[0])

                    dispatch_candidates = robot_tasks + prioritized_human_tasks

                    for t in dispatch_candidates:
                        if t.actor.startswith("HUMAN") and self.human_busy.get(t.actor, False):
                            continue
                        if t.actor.startswith("ROBOT") and self.robot_busy:
                            continue

                        with self.threads_lock:
                            already_running = any(
                                th.name in [f"RobotTask-{t.task_id}", f"HumanTask-{t.task_id}"]
                                for th in self.threads if th.is_alive()
                            )
                        if not already_running:
                            self.dispatch_task(t)

                        with self.threads_lock:
                            if sum(1 for th in self.threads if th.is_alive()) >= self.max_workers:
                                break

                    time.sleep(0.01)

                if self.all_completed() and self.run_start_time is not None:
                    self.orchestration_end_time = time.time()
                    session_duration = self.orchestration_end_time - self.run_start_time
                    execution_duration = max(0.0, self.orchestration_end_time - self.execution_start_time)

                    logger.info(
                        f"[ORC] ✅ All tasks finished. Session: {session_duration:.2f}s, "
                        f"Execution: {execution_duration:.2f}s"
                    )

                    actors = {"ROBOT", "HUMAN1", "HUMAN2"}
                    for actor in actors:
                        last_finish = self.actor_last_finish_time.get(actor)
                        if last_finish is not None:
                            idle = max(0.0, self.orchestration_end_time - last_finish)
                            self.actor_idle_accumulator_s[actor] = self.actor_idle_accumulator_s.get(actor, 0.0) + idle
                            try:
                                self.logging_service.log_event(
                                    event_type="actor_idle",
                                    task_name="END_OF_ORCHESTRATION",
                                    duration_s=idle,
                                    actor=actor,
                                    details={
                                        "from_task": self.actor_last_finished_task_id.get(actor),
                                        "to_task": "Execution end",
                                        "idle_start_ts": last_finish,
                                        "idle_end_ts": self.orchestration_end_time,
                                        "cumulative_idle_before_s": self.actor_idle_accumulator_s.get(actor,
                                                                                                      0.0) - idle,
                                    },
                                )
                            except Exception:
                                logger.debug("[ORC] Failed to log actor_idle event", exc_info=True)


                    try:
                        per_actor_task_counts: Dict[str, int] = {}
                        for t in self.tasks.values():
                            per_actor_task_counts[t.actor] = per_actor_task_counts.get(t.actor, 0) + 1

                        for actor, total_idle in self.actor_idle_accumulator_s.items():
                            self.logging_service.log_event(
                                event_type="actor_idle_summary",
                                task_name="ACTOR_IDLE_SUMMARY",
                                duration_s=total_idle,
                                actor=actor,
                                details={
                                    "total_idle_s": total_idle,
                                    "tasks_assigned": per_actor_task_counts.get(actor, 0),
                                    "last_task_id": self.actor_last_finished_task_id.get(actor),
                                    "last_completion_ts": self.actor_all_tasks_completed_time.get(actor),
                                },
                            )
                    except Exception:
                        logger.debug("[ORC] Failed to log actor_idle_summary", exc_info=True)

                    try:
                        self.logging_service.log_event(
                            event_type="orchestration_summary",
                            task_name="ORCHESTRATION_SUMMARY",
                            duration_s=session_duration,
                            actor="ALL",
                            details={
                                "total_tasks": len(self.tasks),
                                "orchestration_start_ts": self.run_start_time,
                                "orchestration_end_ts": self.orchestration_end_time,
                                "execution_start_ts": self.execution_start_time,
                                "execution_duration_s": execution_duration,
                                "actor_idle_s": self.actor_idle_accumulator_s,
                            },
                        )
                    except Exception:
                        logger.debug("[ORC] Failed to log orchestration_summary", exc_info=True)

                    self.run_start_time = None
                    self.execution_start_time = None
                    self.orchestration_end_time = None
                    self.global_idle_start_time = None
                    self.actor_last_finish_time.clear()
                    self.actor_last_assignment_time.clear()
                    self.actor_idle_accumulator_s.clear()
                    self.actor_last_finished_task_id.clear()
                    self.actor_last_assigned_task_id.clear()
                    self.actor_all_tasks_completed_time.clear()
                    # ── Avance automático de secuencia ──
                    if self.session_service is not None:
                        has_more = self.session_service.advance_sequence()
                        if has_more:
                            logger.info(
                                f"[ORC] Secuencia completada — iniciando secuencia "
                                f"{self.session_service.sequence} automáticamente"
                            )
                            # Borrar archivos de estado ANTES de resetear
                            for f in [STATE_FILE, STATUS_FILE]:
                                try:
                                    if os.path.exists(f):
                                        os.remove(f)
                                except Exception:
                                    pass
                            # Resetear estados para la siguiente secuencia
                            self.reset_for_next_run()

            except Exception as e:
                logger.error(f"[ORC] Orchestration loop error: {e}")
            finally:
                self.running = False

        th = threading.Thread(target=orchestration_loop, name="OrchestrationLoop", daemon=True)
        th.start()
        logger.info("🚀 Orchestration engine started")

    def all_completed(self) -> bool:
        active = self.get_active_tasks_for_sequence(
            self.session_service.sequence if self.session_service else 0
        )
        pending = [tid for tid, t in active.items() if not t.is_completed()]
        if pending:
            logger.debug(f"[ORC] all_completed=False, pending: {pending}")
        else:
            logger.info(f"[ORC] all_completed=TRUE for sequence {self.session_service.sequence if self.session_service else 0}")
        return all(t.is_completed() for t in active.values())
    
    def update_task_actor(self, task_id: str, actor: str) -> Dict[str, Any]:
        if task_id not in self.tasks:
            raise ValueError(f"Task {task_id} not found")
        self.tasks[task_id].actor = actor
        logger.info(f"✏️ Task {task_id} actor updated to {actor}")

        # Aplicar restricciones de pack automáticamente
        pack_changed = 0
        for task_a_id, task_b_id in TASK_PACKS:
            if task_id == task_a_id and task_b_id in self.tasks:
                if self.tasks[task_b_id].actor != actor:
                    self.tasks[task_b_id].actor = actor
                    pack_changed += 1
                    logger.info(f"[ORC] Pack: {task_b_id} → {actor} (synced with {task_a_id})")
            elif task_id == task_b_id and task_a_id in self.tasks:
                if self.tasks[task_a_id].actor != actor:
                    self.tasks[task_a_id].actor = actor
                    pack_changed += 1
                    logger.info(f"[ORC] Pack: {task_a_id} → {actor} (synced with {task_b_id})")

        try:
            self.write_status_snapshot()
        except Exception as e:
            logger.warning(f"[ORC] Failed to write snapshot after actor update: {e}")

        
        # Aplicar restricciones unidireccionales
        for task_a_id, task_b_id in UNIDIRECTIONAL_HUMAN_CONSTRAINTS:
            if task_id == task_a_id and task_b_id in self.tasks:
                if actor == "HUMAN1":
                    # Si A va al humano, B también debe ir al humano
                    if self.tasks[task_b_id].actor != "HUMAN1":
                        self.tasks[task_b_id].actor = "HUMAN1"
                        logger.info(f"[ORC] Unidirectional: {task_b_id} → HUMAN1 (forced by {task_a_id})")

        return {
            "status":       "updated",
            "task_id":      task_id,
            "actor":        actor,
            "pack_synced":  pack_changed,
        }

    def build_instruction_image_url(self, image_name: Optional[str]) -> Optional[str]:
        if not image_name:
            return None
        return f"{self.instruction_image_base_path}/{image_name}"

    def get_all_robot_task_targets(self) -> List[Dict[str, Any]]:
        """
        Gathers all pick and place targets from all robot tasks.
        """
        targets = []
        for task in self.tasks.values():
            if task.actor.startswith("ROBOT"):
                payload = task.payload
                targets.append({
                    "task_id": task.task_id,
                    "description": task.description,
                    "part": payload.get("part"),
                    "pick_location": {
                        "board": payload.get("pick_board"),
                        "x": payload.get("pick_grid_x"),
                        "y": payload.get("pick_grid_y"),
                    },
                })
        return targets

    def build_piece_image_url(self, image_name: Optional[str]) -> Optional[str]:
        if not image_name:
            return None
        return f"{self.piece_image_base_path}/{image_name}"

    def get_status(self) -> Dict[str, Any]:
        unique_humans = {t.actor for t in self.tasks.values() if t.actor.startswith("HUMAN")}
        pending_tasks: List[Dict[str, Any]] = []

        for human_id in unique_humans:
            info = self.human_handler.get_pending_tasks(human_id)
            for p in info.get("pending", []):
                p["instruction_image_url"] = self.build_instruction_image_url(p.get("instruction_image"))
                piece_name = p.get("piece_image") or p.get("part")
                if piece_name:
                    p["piece_image"] = piece_name
                    p["piece_image_url"] = self.build_piece_image_url(piece_name)
            pending_tasks.extend(info.get("pending", []))

        return {
            "running": self.running,
            "paused": self.is_paused(),
            "crashed_task": self.get_crashed_task(),
            "total_tasks": len(self.tasks),
            "completed_tasks": sum(1 for t in self.tasks.values() if t.is_completed()),
            "assignment": self.get_assignment_timing(),
            "tasks": {
                tid: {
                    "description": t.description,
                    "actor": t.actor,
                    "status": t.get_status(),
                    "dependencies": t.dependencies
                }
                for tid, t in self.tasks.items()
            },
            "pending_human_tasks": pending_tasks
        }

    def get_all_tasks(self) -> Dict[str, Any]:
        """Get overview of all tasks"""
        tasks_overview = []
        for task_id, task in self.tasks.items():
            img_name = task.payload.get("instruction_image")
            piece_name = task.payload.get("piece_image")
            # Safely read optional part information from payload
            part_name = None
            if isinstance(task.payload, dict):
                part_name = task.payload.get("part")

            tasks_overview.append({
                "task_id": task_id,
                "description": task.description,
                "actor": task.actor,
                "status": task.get_status(),
                "dependencies": task.dependencies,
                "completed": task.is_completed(),
                "fixed_to_human": bool(task.payload.get("fixed_to_human", False)),
                "part": part_name,
                "instruction_image": img_name,
                "instruction_image_url": self.build_instruction_image_url(img_name),
                "piece_image": piece_name,
                "piece_image_url": self.build_piece_image_url(piece_name),
            })

        return {
            "total_tasks": len(self.tasks),
            "completed_tasks": sum(1 for t in self.tasks.values() if t.is_completed()),
            "tasks": tasks_overview
        }

    def write_status_snapshot(self) -> None:
        try:
            overview = {
                "timestamp": time.time(),
                "crashed_task": self.get_crashed_task(),
                "total_tasks": len(self.tasks),
                "completed_tasks": sum(1 for t in self.tasks.values() if t.is_completed()),
                "assignment": {
                    "in_progress": self.assignment_in_progress,
                    "started_at": self.assignment_start_time,
                    "duration_s": self.assignment_duration_s,
                },
                "tasks": [
                    {
                        "task_id": tid,
                        "description": t.description,
                        "actor": t.actor,
                        "status": t.get_status(),
                        "dependencies": t.dependencies,
                        "completed": t.is_completed(),
                        "fixed_to_human": bool(t.payload.get("fixed_to_human", False)),
                        "instruction_image": t.payload.get("instruction_image"),
                        "instruction_image_url": self.build_instruction_image_url(t.payload.get("instruction_image")),
                        "piece_image": t.payload.get("piece_image"),
                        "piece_image_url": self.build_piece_image_url(t.payload.get("piece_image")),
                        "completed_steps": list(getattr(t, "completed_steps", [])),
                        "last_safe_pose": t.payload.get("last_safe_pose"),
                        "gripper_state": t.payload.get("gripper_state"),
                    }
                    for tid, t in self.tasks.items()
                ],
                "boards": {
                    name: {
                        "origin_pose_robot": getattr(b, "origin_pose_robot", None),
                        "spacing_m":   getattr(b, "spacing_m",   0.04),
                        "spacing_x_m": getattr(b, "spacing_x_m", None),
                        "spacing_y_m": getattr(b, "spacing_y_m", None),
                    }
                    for name, b in self.boards.items()
                }
            }
            with open(STATUS_FILE, "w", encoding="utf-8") as f:
                json.dump(overview, f, indent=2)
            logger.info(f"💾 Status snapshot written: {STATUS_FILE}")
        except Exception as e:
            logger.error(f"❌ Failed to write status snapshot: {e}")

    def load_status_snapshot_on_start(self) -> int:
        if not os.path.exists(STATUS_FILE):
            return 0
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    return 0
                state = json.loads(content)
        except json.JSONDecodeError as e:
            logger.warning(f"Status file corrupted ({STATUS_FILE}): {e}, skipping restore")
            return 0
        except Exception as e:
            logger.warning(f"Failed to read {STATUS_FILE}: {e}")
            return 0

        # --- Boards laden (nur wenn leer) ---
        try:
            if not self.boards:
                boards_state = state.get("boards", {})
                for name, b in boards_state.items():
                    try:
                        self.boards[name] = WorkpieceBoard(
                            origin_pose_robot=b.get("origin_pose_robot") or [0, 0, 0, 0, 0, 0],
                            spacing_m=b.get("spacing_m", 0.04),    
                            spacing_x_m=b.get("spacing_x_m"),
                            spacing_y_m=b.get("spacing_y_m"),
                        )
                        logger.info(f"♻️ Restored board: {name}")
                    except Exception as e:
                        logger.warning(f"Failed to restore board {name}: {e}")
        except Exception as e:
            logger.warning(f"Failed to restore boards from {STATUS_FILE}: {e}")

        applied = 0
        tasks_list = state.get("tasks", [])
        for entry in tasks_list:
            tid = entry.get("task_id")
            t = self.tasks.get(tid)
            if not t:
                continue
            try:
                status = entry.get("status", "PENDING")
                completed = bool(entry.get("completed", False))
                with t.lock:
                    t.status = status
                    t.completed = completed
                t.completed_steps = list(entry.get("completed_steps", []))
                if isinstance(t.payload, dict):
                    t.payload["last_safe_pose"] = entry.get("last_safe_pose")
                    t.payload["gripper_state"] = entry.get("gripper_state")
                applied += 1
            except Exception as e:
                logger.warning(f"Failed to apply status for {tid}: {e}")
        try:
            if state.get("crashed_task"):
                self.set_crashed_task(state.get("crashed_task"))
            self.running = bool(state.get("running", False))
            with self.pause_lock:
                self.paused = bool(state.get("paused", False))
        except Exception:
            pass
        try:
            assignment_state = state.get("assignment", {}) or {}
            self.assignment_in_progress = bool(assignment_state.get("in_progress", False))
            self.assignment_start_time = assignment_state.get("started_at")
            self.assignment_duration_s = assignment_state.get("duration_s")
        except Exception:
            pass
        return applied

    def ensure_tasks_loaded_on_start(self) -> int:
        created = 0
        if self.tasks:
            return 0

        if os.path.exists(DEFINITION_FILE):
            try:
                with open(DEFINITION_FILE, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content:
                    definition = json.loads(content)
                    self.tasks = {}
                    self.boards = {}
                    self.load_tasks_from_json(definition)
                    created = len(definition.get("tasks", []))
                    logger.info(f"[ORC] Preloaded definitions from {DEFINITION_FILE}: {created} tasks")
                    return created
                else:
                    logger.info(f"[ORC] Definition file empty: {DEFINITION_FILE}")
            except Exception as e:
                logger.warning(f"[ORC] Failed to preload from {DEFINITION_FILE}: {e}")

        if not os.path.exists(STATUS_FILE):
            logger.info("[ORC] No status file present, nothing to preload.")
            return 0
        try:
            with open(STATUS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    logger.info("[ORC] Status file empty, nothing to preload.")
                    return 0
                snapshot = json.loads(content)
        except Exception as e:
            logger.warning(f"[ORC] Failed to read {STATUS_FILE}: {e}")
            return 0

        try:
            if not self.boards:
                boards_snapshot = snapshot.get("boards", {})
                for name, b in boards_snapshot.items():
                    try:
                        self.boards[name] = WorkpieceBoard(
                            origin_pose_robot=b.get("origin_pose_robot") or [0, 0, 0, 0, 0, 0],
                            spacing_m=b.get("spacing_m", 0.04),
                            spacing_x_m=b.get("spacing_x_m"),
                            spacing_y_m=b.get("spacing_y_m"),
                        )
                        logger.info(f"[ORC] Preloaded board from snapshot: {name}")
                    except Exception as e:
                        logger.warning(f"[ORC] Failed to preload board {name}: {e}")
        except Exception as e:
            logger.warning(f"[ORC] Failed to preload boards from snapshot: {e}")

        tasks_list = snapshot.get("tasks", [])
        for entry in tasks_list:
            tid = entry.get("task_id")
            if not tid or tid in self.tasks:
                continue
            try:
                description = entry.get("description", "")
                actor = entry.get("actor", "ROBOT")
                dependencies = entry.get("dependencies", [])
                payload = {
                    "instruction_image": entry.get("instruction_image"),
                    "piece_image": entry.get("piece_image"),
                    "fixed_to_human": bool(entry.get("fixed_to_human", False)),
                    "last_safe_pose": entry.get("last_safe_pose"),
                    "gripper_state": entry.get("gripper_state"),
                }
                task = OrchestrationTask(
                    task_id=tid,
                    description=description,
                    actor=actor,
                    dependencies=dependencies,
                    payload=payload
                )
                with task.lock:
                    task.status = entry.get("status", "PENDING")
                    task.completed = bool(entry.get("completed", False))
                task.completed_steps = list(entry.get("completed_steps", []))
                self.tasks[tid] = task
                created += 1
            except Exception as e:
                logger.warning(f"[ORC] Failed to create task from snapshot for {tid}: {e}")

        logger.info(f"[ORC] Preloaded {created} tasks from {STATUS_FILE}")
        return created

    def reset(self):
        """Reset orchestration engine to initial state"""
        self.tasks = {}
        self.boards = {}
        self.running = False
        self.paused = False
        self.clear_crashed_task()
        self.human_handler.confirmed_tasks.clear()
        self.human_handler.pending_confirmations.clear()

        self.stop_threads()
        self.assignment_in_progress = False
        self.assignment_start_time = None
        self.assignment_duration_s = None
        self.run_start_time = None
        self.execution_start_time = None
        self.orchestration_end_time = None
        self.global_idle_start_time = None
        self.actor_last_finish_time.clear()
        self.actor_last_assignment_time.clear()
        self.actor_idle_accumulator_s.clear()
        self.actor_last_finished_task_id.clear()
        self.actor_last_assigned_task_id.clear()
        self.actor_all_tasks_completed_time.clear()

        try:
            if os.path.exists(STATE_FILE):
                os.remove(STATE_FILE)
                logger.info(f"🧹 Persistenten State gelöscht: {STATE_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Konnte {STATE_FILE} nicht löschen: {e}")

        try:
            if os.path.exists(STATUS_FILE):
                os.remove(STATUS_FILE)
                logger.info(f"🧹 Status snapshot gelöscht: {STATUS_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Konnte {STATUS_FILE} nicht löschen: {e}")

        try:
            if os.path.exists(DEFINITION_FILE):
                os.remove(DEFINITION_FILE)
                logger.info(f"🧹 Definition snapshot gelöscht: {DEFINITION_FILE}")
        except Exception as e:
            logger.warning(f"⚠️ Konnte {DEFINITION_FILE} nicht löschen: {e}")

        logger.info("🔄 Orchestration engine reset complete")

    def reset_for_next_run(self):
        """Reset solo los estados — Tasks/Boards se mantienen"""
        self.stop_threads()

        # Solo resetear las tareas de todas las secuencias
        # (las completadas de secuencias anteriores se mantienen como referencia)
        for task in self.tasks.values():
            task.completed = False
            task.status = "PENDING"
            task.completed_steps = []
            task.payload.pop("last_safe_pose", None)
            task.payload.pop("gripper_state", None)

        self.human_handler.confirmed_tasks.clear()
        self.human_handler.pending_confirmations.clear()
        self.clear_crashed_task()

        self.running = False
        self.paused = False
        self.run_start_time = None
        self.execution_start_time = None
        self.assignment_in_progress = False
        self.assignment_start_time = None
        self.assignment_duration_s = None

        for f in [STATE_FILE, STATUS_FILE]:
            try:
                if os.path.exists(f):
                    os.remove(f)
            except Exception as e:
                logger.warning(f"⚠️ No se pudo borrar {f}: {e}")

        logger.info("🔄 Reset for next run - Tasks reloaded")

    def stop_threads(self):
        # 1. Signal threads to stop
        self.stop_event.set()
        self.running = False

        # 2. Wait briefly for threads to finish and clean up list
        with self.threads_lock:
            # We join with a small timeout so the API doesn't hang forever
            for th in self.threads:
                if th.is_alive():
                    th.join(timeout=0.2)
            self.threads = []
            self.human_busy.clear()
            self.robot_busy = False

        # 3. CRITICAL: Clear the event so the NEXT start can run
        self.stop_event.clear()

    def _update_actor_all_tasks_completed(self, actor: str, finish_ts: float) -> None:
        try:
            actor_tasks = [t for t in self.tasks.values() if t.actor == actor]
            if not actor_tasks:
                return
            if all(t.is_completed() for t in actor_tasks):
                # Nur einmal setzen
                if actor not in self.actor_all_tasks_completed_time:
                    self.actor_all_tasks_completed_time[actor] = finish_ts
        except Exception:
            logger.debug("[ORC] Failed to update actor_all_tasks_completed_time", exc_info=True)

    def _load_original_actors_from_definition(self) -> Dict[str, str]:
        original: Dict[str, str] = {}
        if not os.path.exists(DEFINITION_FILE):
            logger.warning("[ORC] No orchestration_definition.json present – cannot restore static actors")
            return original
        try:
            with open(DEFINITION_FILE, "r", encoding="utf-8") as f:
                definition = json.load(f)
            for t in definition.get("tasks", []):
                tid = t.get("task_id")
                actor = t.get("actor")
                if tid and isinstance(actor, str) and actor.strip():
                    original[tid] = actor
        except Exception as e:
            logger.warning(f"[ORC] Failed to load original actors from {DEFINITION_FILE}: {e}")
        return original

    def restore_static_task_actors(self) -> dict:
        original = self._load_original_actors_from_definition()
        if not original:
            return {"mode": "static", "changed": 0, "per_actor": {}, "warning": "no_definition"}

        changed = 0
        per_actor: Dict[str, int] = {}

        with self.threads_lock:
            for tid, task in self.tasks.items():
                if tid not in original:
                    continue
                target_actor = original[tid]
                if task.actor == target_actor:
                    continue
                old = task.actor
                task.actor = target_actor
                changed += 1
                per_actor[target_actor] = per_actor.get(target_actor, 0) + 1
                logger.debug(f"[ORC] Static mode: task {tid} actor {old} -> {target_actor}")

        if changed:
            try:
                self.write_status_snapshot()
            except Exception as e:
                logger.warning(f"[ORC] Failed to write status snapshot after static restore: {e}")

        logger.info(f"[ORC] Static mode applied: {changed} tasks reset to original actors (per_actor={per_actor})")
        return {"mode": "static", "changed": changed, "per_actor": per_actor}
