import logging
import threading
import time
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class HumanTaskHandler:
    """Handles human task confirmations via API callbacks (+ diagnostics why nothing is pending)."""

    def __init__(self):
        self.pending_confirmations: Dict[str, Dict[str, Any]] = {}
        self.confirmed_tasks: set = set()
        self.lock = threading.Lock()
        self.engine = None  # optional OrchestrationEngine context for diagnostics

    def set_engine(self, engine) -> None:
        """Attach engine context so we can explain blocking reasons when nothing is pending."""
        self.engine = engine

    def request_confirmation(
        self,
        task_id: str,
        task_description: str,
        human_id: str,
        instruction_image: Optional[str] = None,
        piece_image: Optional[str] = None,
        priority: int = 1,
    ) -> str:
        """Store pending confirmation request"""
        with self.lock:
            self.pending_confirmations[task_id] = {
                "task_id": task_id,
                "description": task_description,
                "human_id": human_id,
                "priority": int(priority),
                "timestamp": time.time(),
                "instruction_image": instruction_image,
                "piece_image": piece_image
            }
        logger.info(f"⏳ Human task {task_id} waiting for {human_id} confirmation")
        return task_id

    def confirm_task(self, task_id: str) -> bool:
        """Mark task as confirmed"""
        with self.lock:
            if task_id in self.pending_confirmations:
                self.confirmed_tasks.add(task_id)
                del self.pending_confirmations[task_id]
                logger.info(f"✅ Task {task_id} confirmed")
                return True
        return False

    def is_task_confirmed(self, task_id: str) -> bool:
        """Check if task is confirmed"""
        with self.lock:
            return task_id in self.confirmed_tasks

    def _blocking_info_when_no_pending(self, human_id: str) -> Dict[str, Any]:
        blocked = {"has_work": False, "reasons": [], "blocking_dependencies": []}

        engine = self.engine
        if engine is None:
            blocked["reasons"].append({
                "code": "NO_ENGINE_CONTEXT",
                "message": "No engine context available; cannot analyze blocking reasons.",
                "details": {},
            })
            return blocked

        # global state
        try:
            if getattr(engine, "paused", False):
                blocked["reasons"].append({"code": "PAUSED", "message": "Orchestration is paused.", "details": {}})
            if not getattr(engine, "running", False):
                blocked["reasons"].append({"code": "NOT_RUNNING", "message": "Orchestration is not running.", "details": {}})
        except Exception:
            pass

        # crash / safety-stop waiting
        crashed_task_id = None
        try:
            crashed_task_id = engine.get_crashed_task()
        except Exception:
            crashed_task_id = getattr(engine, "crashed_task", None)
        if crashed_task_id:
            blocked["reasons"].append({
                "code": "CRASH_WAITING_CONFIRMATION",
                "message": "A safety stop/crash is active — waiting for confirmation or recovery is in progress.",
                # "details": {"crashed_task_id": crashed_task_id},
            })

        tasks = getattr(engine, "tasks", {}) or {}

        # --- Detect "done for this run" (no remaining work for this human) ---
        all_human_tasks_for_user = []
        open_human_tasks_for_user = []
        for t in tasks.values():
            try:
                is_for_human = (getattr(t, "actor", None) == human_id) or ((getattr(t, "payload", {}) or {}).get("human_id") == human_id)
                if not is_for_human:
                    continue
                all_human_tasks_for_user.append(t)
                if not (getattr(t, "completed", False) or getattr(t, "status", "").upper() == "COMPLETED"):
                    open_human_tasks_for_user.append(t)
            except Exception:
                continue

        # If there are tasks for this human, but none are open -> done for this run
        if all_human_tasks_for_user and not open_human_tasks_for_user:
            blocked["reasons"].append({
                "code": "DONE_FOR_THIS_RUN",
                "message": f"You are done for this run ({human_id}).",
                # "details": {"total_human_tasks": len(all_human_tasks_for_user)},
            })
            return blocked

        # find human tasks for this human_id (not completed)
        human_tasks = []
        for t in tasks.values():
            try:
                if (getattr(t, "actor", None) == human_id or (getattr(t, "payload", {}) or {}).get("human_id") == human_id) and not (
                    getattr(t, "completed", False) or getattr(t, "status", "").upper() == "COMPLETED"
                ):
                    human_tasks.append(t)
            except Exception:
                continue

        if not human_tasks:
            blocked["reasons"].append({
                "code": "NO_TASKS",
                "message": f"No tasks exist for {human_id}.",
                # "details": {},
            })
            return blocked

        # Choose only the NEXT human task, not all
        def _task_order_key(task_obj):
            payload = getattr(task_obj, "payload", {}) or {}
            for k in ("task_index", "index", "order", "sequence"):
                v = payload.get(k)
                if isinstance(v, (int, float)):
                    return (0, int(v), str(getattr(task_obj, "task_id", "")))
            return (1, 10**9, str(getattr(task_obj, "task_id", "")))

        next_task = sorted(human_tasks, key=_task_order_key)[0]

        # dependencies blocking ONLY for next_task
        payload = getattr(next_task, "payload", {}) or {}
        deps = payload.get("dependencies") or payload.get("depends_on") or getattr(next_task, "dependencies", []) or []
        if isinstance(deps, str):
            deps = [deps]

        missing = []
        for dep_id in deps:
            dep = tasks.get(dep_id)
            if not dep or not (getattr(dep, "completed", False) or getattr(dep, "status", "").upper() == "COMPLETED"):
                missing.append(dep_id)

        if missing:
            blocked["reasons"].append({
                "code": "WAITING_FOR_DEPENDENCIES",
                "message": "The next task is blocked by dependencies.",
                # "details": {"task_id": getattr(next_task, "task_id", None), "missing_count": len(missing)},
            })
            blocked["blocking_dependencies"] = [{"task_id": getattr(next_task, "task_id", None), "missing": missing}]
            return blocked

        blocked["reasons"].append({
            "code": "NOT_DISPATCHED_YET",
            "message": "The next task has not been requested for confirmation yet (not reached).",
            # "details": {"task_id": getattr(next_task, "task_id", None)},
        })
        return blocked

    def get_pending_tasks(self, human_id: str) -> Dict[str, Any]:
        """
        Returns always structured info:
          { "pending": [...], "blocked": {...} }
        """
        with self.lock:
            pending = [
                {
                    "task_id": t["task_id"],
                    "description": t["description"],
                    "human_id": t["human_id"],
                    "priority": t.get("priority", 0),
                    "instruction_image": t.get("instruction_image"),
                    "piece_image": t.get("piece_image"),
                }
                for t in self.pending_confirmations.values()
                if t["human_id"] == human_id
            ]

        if pending:
            return {"pending": pending, "blocked": {"has_work": True, "reasons": [], "blocking_dependencies": []}}
        return {"pending": [], "blocked": self._blocking_info_when_no_pending(human_id)}
