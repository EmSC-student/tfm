from dataclasses import dataclass
from typing import Optional, List, Dict, Any
import logging
import threading
import json
import os


logger = logging.getLogger(__name__)
STATE_FILE = "orchestration_state.json"


@dataclass
class Task:
    task_id: int
    name: str
    instruction: str
    image: str
    time_human: int
    time_robot: int
    robot_code: str
    fixed_to_human: bool = False

    def __repr__(self) -> str:
        return f"Task(id={self.task_id}, name='{self.name}', fixed_to_human={self.fixed_to_human})"


class OrchestrationTask:
    """Task wrapper for orchestration"""

    def __init__(self, task_id: str, description: str, actor: str,
                 dependencies: List[str], payload: Dict[str, Any]):
        self.task_id = task_id
        self.description = description
        self.actor = actor
        self.dependencies = dependencies
        self.payload = payload
        self.completed = False
        self.status = "PENDING"
        self.lock = threading.Lock()
        self.steps: List[str] = []
        self.completed_steps: List[str] = []

    def mark_completed(self):
        with self.lock:
            self.completed = True
            self.status = "COMPLETED"

    def set_running(self):
        with self.lock:
            self.status = "RUNNING"

    def is_completed(self) -> bool:
        with self.lock:
            return self.completed

    def get_status(self) -> str:
        with self.lock:
            return self.status

    def add_step(self, step_name: str):
        if step_name not in self.steps:
            self.steps.append(step_name)

    def mark_step_completed(self, step_name: str):
        if step_name not in self.completed_steps:
            self.completed_steps.append(step_name)
            self.save_state()

    def save_state(self):
        """Persist task step progress and robot pose"""
        state = {}
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r") as f:
                    state = json.load(f)
            except Exception:
                state = {}

        state[self.task_id] = {
            "completed_steps": self.completed_steps,
            "last_safe_pose": self.payload.get("last_safe_pose", None),
            "gripper_state": self.payload.get("gripper_state", None)
        }

        try:
            with open(STATE_FILE, "w") as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save state for task {self.task_id}: {e}")

    def load_state(self):
        """Load persisted state for this task"""
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE, "r", encoding='utf-8') as f:
                content = f.read().strip()
                if not content:
                    logger.debug(f"State file empty for task {self.task_id}")
                    return
                state = json.loads(content)
                task_state = state.get(self.task_id, {})
                self.completed_steps = task_state.get("completed_steps", [])
                self.payload["last_safe_pose"] = task_state.get("last_safe_pose")
                self.payload["gripper_state"] = task_state.get("gripper_state")
        except json.JSONDecodeError as e:
            logger.warning(f"State file corrupted for task {self.task_id}: {e}, skipping")
        except Exception as e:
            logger.error(f"Failed to load state for task {self.task_id}: {e}")
