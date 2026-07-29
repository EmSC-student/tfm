import logging
import threading
from typing import Dict, Any, List

from app.services.logging_service import LoggingService
from app.services.robot_adapter import RobotAdapter

logger = logging.getLogger(__name__)
robot_lock = threading.Lock()


# ----------------- RobotService -----------------
class RobotService:
    """Simplified RobotService for API endpoints"""

    def __init__(self, robot_adapter: RobotAdapter, logging_service: LoggingService):
        self.robot_adapter = robot_adapter
        self.logging_service = logging_service
        self.engine = None
        logger.info("✅ RobotService initialized")

    def movel(self, pose: List[float], a: float = 0.3, v: float = 0.4) -> bool:
        logger.debug(f"movel: pose={pose}, a={a}, v={v}")
        result = self.robot_adapter.movel(pose, a, v)
        logger.debug(f"movel completed: pose={pose}, a={a}, v={v}, result={result}, status=completed")
        return result

    def movej(self, joints: List[float], a: float = 1, v: float = 1.2) -> bool:
        logger.debug(f"movej: joints={joints}, a={a}, v={v}")
        result = self.robot_adapter.movej(joints, a, v)
        logger.debug(f"movej completed: joints={joints}, a={a}, v={v}, result={result}, status=completed")
        return result

    def open_gripper(self, mm: float = None) -> bool:
        logger.debug(f"open_gripper: mm={mm}")
        result = self.robot_adapter.open_gripper(mm)
        logger.debug(f"open_gripper completed: pose={mm}, result={result}, status=completed")
        return result

    def close_gripper(self, mm: float = 0) -> bool:
        logger.debug(f"close_gripper: mm={mm}")
        result = self.robot_adapter.close_gripper(mm)
        logger.debug(f"close_gripper completed: mm={mm}, result={result}")
        return result

    def initialize_robot(self):
        logger.debug("initialize_robot")
        return self.robot_adapter.initialize_robot()

    def get_robot_status(self):
        logger.debug("get_robot_status")
        status = self.robot_adapter.get_robot_status()
        logger.debug(f"get_robot_status completed: status={status}")
        return status

    def reset_error(self):
        logger.debug("reset_error")
        return self.robot_adapter.reset_error()

    def restart_robot(self):
        logger.debug("restart_robot")
        return self.robot_adapter.restart_robot()

    def is_in_safety_stop(self) -> bool:
        logger.debug("is_in_safety_stop")
        status = self.robot_adapter.is_in_safety_stop()
        logger.debug(f"is_in_safety_stop completed: status={status}")
        return status

    def unlock_protective_stop(self):
        logger.debug("unlock_protective_stop")
        return self.robot_adapter.unlock_protective_stop()

    def disconnect(self):
        logger.debug("disconnect")
        return self.robot_adapter.disconnect()

    def stop_motion(self):
        logger.debug("stop_motion")
        return self.robot_adapter.stop_motion()

    def get_state(self) -> Dict[str, Any]:
        """Returns robot + orchestrator status"""
        try:
            from main import orchestration_engine
            status = orchestration_engine.get_status()
            robot_status = self.robot_adapter.get_robot_status()
            return {
                "robot_mode": self.robot_adapter.mode,
                "robot_status": robot_status,
                "orchestrator_status": status
            }
        except Exception as e:
            logger.error(f"❌ Error getting state: {e}")
            return {"state": "UNKNOWN", "error": str(e)}

    def set_engine(self, engine) -> None:
        """Attach engine context so we can explain blocking reasons when nothing is pending."""
        self.engine = engine

    def get_pending_tasks(self) -> Dict[str, Any]:
        from app.services.orchestrator_service import OrchestrationEngine  # type: ignore

        blocked: Dict[str, Any] = {
            "has_work": False,
            "reasons": [],
            "blocking_dependencies": [],
        }

        pending: List[Dict[str, Any]] = []

        if self.engine is None or not isinstance(self.engine, OrchestrationEngine):
            blocked["reasons"].append({
                "code": "NO_ENGINE_CONTEXT",
                "message": "No orchestration engine context for robot; cannot analyze blocking reasons.",
                "details": {},
            })
            return {"pending": pending, "blocked": blocked}

        if not getattr(self.engine, "running", False):
            return {"pending": pending, "blocked": blocked}

        tasks = getattr(self.engine, "tasks", {}) or {}
        running_robot_tasks = [
            t for t in tasks.values()
            if getattr(t, "actor", "").startswith("ROBOT")
            and getattr(t, "status", "").upper() == "RUNNING"
        ]
        if running_robot_tasks:
            current = running_robot_tasks[0]
            pending.append({
                "task_id": getattr(current, "task_id", None),
                "description": getattr(current, "description", ""),
                "actor": getattr(current, "actor", "ROBOT"),
                "status": getattr(current, "status", "RUNNING"),
            })
            blocked["has_work"] = True
            return {"pending": pending, "blocked": blocked}

        # Pausiert?
        if getattr(self.engine, "paused", False):
            blocked["reasons"].append({
                "code": "PAUSED",
                "message": "Orchestration is paused.",
                "details": {},
            })

        # Crash-/Safety-Stop?
        crashed_task_id = None
        try:
            crashed_task_id = self.engine.get_crashed_task()
        except Exception:
            crashed_task_id = getattr(self.engine, "crashed_task", None)
        if crashed_task_id:
            blocked["reasons"].append({
                "code": "CRASH_WAITING_CONFIRMATION",
                "message": "A safety stop/crash is active — waiting for recovery or user confirmation.",
            })

        robot_tasks = [t for t in tasks.values() if getattr(t, "actor", "").startswith("ROBOT")]
        open_robot_tasks = [
            t for t in robot_tasks
            if not (getattr(t, "completed", False) or getattr(t, "status", "").upper() == "COMPLETED")
        ]

        if robot_tasks and not open_robot_tasks:
            blocked["reasons"].append({
                "code": "DONE_FOR_THIS_RUN",
                "message": "Robot has finished all tasks for this run.",
            })
            return {"pending": pending, "blocked": blocked}

        if not robot_tasks:
            blocked["reasons"].append({
                "code": "NO_ROBOT_TASKS",
                "message": "No robot tasks are defined in the current orchestration.",
            })
            return {"pending": pending, "blocked": blocked}

        def _task_order_key(task_obj):
            payload = getattr(task_obj, "payload", {}) or {}
            for k in ("task_index", "index", "order", "sequence"):
                v = payload.get(k)
                if isinstance(v, (int, float)):
                    return (0, int(v), str(getattr(task_obj, "task_id", "")))
            return (1, 10**9, str(getattr(task_obj, "task_id", "")))

        next_task = sorted(open_robot_tasks, key=_task_order_key)[0]

        payload = getattr(next_task, "payload", {}) or {}
        deps = (
            payload.get("dependencies")
            or payload.get("depends_on")
            or getattr(next_task, "dependencies", [])
            or []
        )
        if isinstance(deps, str):
            deps = [deps]

        missing = []
        for dep_id in deps:
            dep = tasks.get(dep_id)
            if not dep or not (
                getattr(dep, "completed", False)
                or getattr(dep, "status", "").upper() == "COMPLETED"
            ):
                missing.append(dep_id)

        if missing:
            blocked["reasons"].append({
                "code": "WAITING_FOR_DEPENDENCIES",
                "message": "The next robot task is blocked by dependencies.",
            })
            blocked["blocking_dependencies"] = [
                {"task_id": getattr(next_task, "task_id", None), "missing": missing}
            ]
            return {"pending": pending, "blocked": blocked}

        blocked["has_work"] = True
        blocked["reasons"].append({
            "code": "NOT_DISPATCHED_YET",
            "message": "The next robot task has not been dispatched yet.",
        })
        return {"pending": pending, "blocked": blocked}
