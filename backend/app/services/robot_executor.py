import logging
import threading
import time
import math
from typing import List, Dict, Any, Optional
import numpy as np

from app.core.config import SAFE_Z, INITIAL_POSE, INITIAL_POSE_L
from app.services.robot_service import RobotService
from app.models.task import OrchestrationTask
from app.models.board import WorkpieceBoard
from app.services.human_handler import HumanTaskHandler

logger = logging.getLogger(__name__)

class RotationManager:
    """Handles rotations (from original demo)"""
    def __init__(self):
        r_x = self._rotation_matrix('x', 180)
        r_z = self._rotation_matrix('z', -180)
        self.base = r_z @ r_x

    @staticmethod
    def _rotation_matrix(axis: str, angle_deg: float) -> np.ndarray:
        angle = math.radians(angle_deg)
        ax = axis.lower()
        if ax == 'x':
            return np.array([[1, 0, 0], [0, math.cos(angle), -math.sin(angle)], [0, math.sin(angle), math.cos(angle)]])
        elif ax == 'y':
            return np.array([[math.cos(angle), 0, math.sin(angle)], [0, 1, 0], [-math.sin(angle), 0, math.cos(angle)]])
        elif ax == 'z':
            return np.array([[math.cos(angle), -math.sin(angle), 0], [math.sin(angle), math.cos(angle), 0], [0, 0, 1]])
        raise ValueError("axis must be x, y, or z")

    @staticmethod
    def _rotation_to_vector(R: np.ndarray) -> np.ndarray:
        trace = np.trace(R)
        cos_theta = np.clip((trace - 1.0) / 2.0, -1.0, 1.0)
        theta = math.acos(cos_theta)
        if abs(theta) < 1e-6: return np.array([0.0, 0.0, 0.0])
        rx = (R[2, 1] - R[1, 2]) / (2 * math.sin(theta))
        ry = (R[0, 2] - R[2, 0]) / (2 * math.sin(theta))
        rz = (R[1, 0] - R[0, 1]) / (2 * math.sin(theta))
        axis = np.array([rx, ry, rz])
        norm = np.linalg.norm(axis)
        if norm == 0: return np.array([0.0, 0.0, 0.0])
        return axis / norm * theta

    def get_rotation_vector(self, axis: Optional[str], angle_deg: Optional[float]) -> np.ndarray:
        R = self.base if axis is None else self._rotation_matrix(axis, angle_deg or 0.0) @ self.base
        return self._rotation_to_vector(R)

    def compute_rotation_vector(self, rot_entry: Any) -> np.ndarray:
        def clamp_angle(a):
            if a < -360 or a > 360:
                logger.warning(f"Angle {a}° out of bounds. Clamping to [-360,360].")
                return max(-360, min(360, a))
            return a
        if isinstance(rot_entry, list):
            R = np.array(self.base, dtype=float)
            for r in rot_entry:
                axis, angle = r.get("axis"), clamp_angle(r.get("angle_deg", 0.0))
                if axis: R = self._rotation_matrix(axis, angle) @ R
            return self._rotation_to_vector(R)
        elif isinstance(rot_entry, dict):
            return self.get_rotation_vector(rot_entry.get("axis"), clamp_angle(rot_entry.get("angle_deg", 0.0)))
        return self.get_rotation_vector(None, None)

class RobotCommandExecutor:
    """Executes robot commands with step-level tracking"""

    def __init__(self, robot_service: RobotService, rot_mgr: RotationManager, human_handler: HumanTaskHandler, engine: Any, logging_service: "LoggingService"):
        self.robot_service = robot_service
        self.rot_mgr = rot_mgr
        self.human_handler = human_handler
        self.engine = engine
        self.logging_service = logging_service
        self.lock = threading.Lock()

    def execute_robot_task(self, task: OrchestrationTask, boards: Dict[str, WorkpieceBoard]) -> bool:
        try:
            with self.lock:
                task.load_state()
                steps = self._generate_steps(task, boards)
                logger.info(f"[ORC] Generated {len(steps)} steps for task {task.task_id}")

                for step_name, step_val in steps:
                    if step_name in task.completed_steps:
                        continue

                    if self.engine.get_crashed_task() and self.engine.get_crashed_task() != task.task_id:
                        logger.warning(f"Execution of {task.task_id} paused, another task has crashed.")
                        return False # Pausiert, bis der Crash behoben ist

                    success = self._execute_step(task, step_name, step_val)
                    if not success:
                        logger.error(f"[ORC] Step {step_name} failed for task {task.task_id}. Aborting.")
                        self.engine.set_crashed_task(task.task_id)
                        task.status = "CRASHED"
                        return False

                    task.mark_step_completed(step_name)

                task.mark_completed()
                logger.info(f"✅ Task {task.task_id} completed")
                return True
        except Exception as e:
            logger.error(f"❌ Robot task {task.task_id} failed with exception: {e}", exc_info=True)
            self.engine.set_crashed_task(task.task_id)
            task.status = "CRASHED"
            return False

    def _execute_step(self, task: OrchestrationTask, step_name: str, step_val: Any) -> bool:
        """Executes a single step, handling moves and gripper actions."""
        if "move" in step_name:
            return self._execute_move_step(task, step_name, step_val)
        elif "gripper" in step_name:
            return self._execute_gripper_step(task, step_name, step_val)
        return True # Non-actionable steps are always successful

    def _execute_move_step(self, task: OrchestrationTask, step_name: str, pose: List[float]) -> bool:
        """Execute a single move step with safety stop handling and recovery."""

        # Handle pause/resume
        was_paused = False
        pause_start_time = None
        while self.engine.is_paused():
            if not was_paused:
                logger.info(f"[ORC] Orchestration is paused. Robot movement stopped for step {step_name}.")
                self.robot_service.stop_motion()  # Send stop command only once
                was_paused = True
                pause_start_time = time.time()
                self.logging_service.log_event(
                    event_type="pause",
                    task_name=task.task_id,
                    details={"step": step_name}
                )
            time.sleep(0.01) # Short sleep to avoid busy-waiting

        if was_paused:
            duration = time.time() - pause_start_time
            logger.info(f"[ORC] Orchestration resumed. Continuing with robot movement. Paused for {duration:.2f}s.")
            self.logging_service.log_event(
                event_type="resume",
                task_name=task.task_id,
                duration_s=duration,
                details={"step": step_name}
            )

        # Determine move type from step name
        if "movej" in step_name.lower():
            move_type = "movej"
            move_func = self.robot_service.movej
            move_args = (pose,)
        else:
            move_type = "movel"
            move_func = self.robot_service.movel
            # Specific arguments for final movel
            is_final_move = ("place_movel_to_final" in step_name
                             or "pick_movel_to_pick" in step_name)
            move_args = (pose, 0.05, 0.02) if is_final_move else (pose,)

        logger.info(f"[ORC] Executing {step_name} ({move_type}): {self._format_pose(pose)}")

        success = move_func(*move_args)
        success = success and not self.robot_service.is_in_safety_stop()

        if not success:
            logger.warning(f"[ORC] Safety stop during {step_name}. Initiating recovery.")
            self._handle_safety_stop(task)

            # Retry the move after successful recovery
            logger.info(f"[ORC] Retrying step {step_name} after recovery.")
            success = move_func(*move_args)

        if success:
            task.payload["last_safe_pose"] = pose

        return success

    def _execute_gripper_step(self, task: OrchestrationTask, step_name: str, value: float) -> bool:
        """Executes a gripper action."""
        logger.info(f"[ORC] Executing {step_name}: value={value}mm")

        if "open" in step_name:
            success = self.robot_service.open_gripper(value)
        else: # default to close
            success = self.robot_service.close_gripper(value)

        if success:
            task.payload["gripper_state"] = value
        return success

    def _handle_safety_stop(self, task: OrchestrationTask):
        """Manages the safety stop confirmation and recovery process."""
        task.save_state()
        self.engine.set_crashed_task(task.task_id)

        human_task_id = f"CRASH_CONFIRM_{task.task_id}"
        human_description = f"CRASH detected in {task.task_id}. Manual confirmation required."
        crash_image = task.payload.get("instruction_image")

        self.human_handler.request_confirmation(human_task_id, human_description, "HUMAN1", crash_image)

        logger.info(f"[ORC] Waiting for HUMAN1 confirmation on {human_task_id}...")
        while not self.human_handler.is_task_confirmed(human_task_id):
            time.sleep(0.5)
        logger.info(f"[ORC] Human confirmed {human_task_id}. Starting recovery.")

        # Recovery-Sequenz
        self.robot_service.unlock_protective_stop()
        self.robot_service.reset_error()
        time.sleep(1)

        last_safe_pose = task.payload.get("last_safe_pose")
        if last_safe_pose:
            logger.info(f"[ORC] Moving to last safe pose: {self._format_pose(last_safe_pose)}")
            if not self.robot_service.movel(last_safe_pose):
                raise RuntimeError("Failed to return to safe pose after recovery.")

        self.engine.clear_crashed_task()

    def _generate_steps(self, task: OrchestrationTask, boards: Dict[str, WorkpieceBoard]) -> list:
        """Generates a list of steps for a pick-and-place task."""
        payload = task.payload
        steps = []

        # Pick Sequence
        pick_board = boards[payload.get("pick_board", "storage_blocks")]
        pick_pose = pick_board.logical_to_robot_pose(
            int(payload.get("pick_grid_x", 1)), int(payload.get("pick_grid_y", 1)),
            float(payload.get("pick_height_m", 0)),
            self.rot_mgr.compute_rotation_vector(payload.get("pick_rotation")).tolist()
        )
        pick_approach_offset = self._approach_offset(payload.get("pick_approach", "z-"), float(payload.get("pick_approach_distance_m", 0.04)))
        pick_safe_pose = self._get_safe_pose(pick_pose)
        pick_approach_pose = self._get_approach_pose(pick_pose, pick_approach_offset)
        pick_safe_approach_pose = self._get_safe_pose(pick_approach_pose)

        steps.extend([
            ("pick_movej_inital_pose", INITIAL_POSE),
            ("pick_movel_to_safe_zone", pick_safe_approach_pose),
            ("pick_gripper_open", float(payload.get("pick_gripper", 80.0))),
            ("pick_movel_to_approach", pick_approach_pose),
            ("pick_movel_to_pick", pick_pose),
            ("pick_gripper_close", 0),
            #("pick_movel_retreat_to_approach", pick_approach_pose),
            ("pick_movel_retreat_to_safe", pick_safe_pose)
        ])

        # Place Sequence
        place_board = boards[payload.get("place_board", "assembly_1")]
        place_pose = place_board.logical_to_robot_pose(
            int(payload.get("place_grid_x", 1)), int(payload.get("place_grid_y", 1)),
            float(payload.get("place_height_m", payload.get("pick_height_m", 0))),
            self.rot_mgr.compute_rotation_vector(payload.get("place_rotation")).tolist()
        )

        # 1. Extract values with explicit defaults
        # This says: "Look for 'place_approach', if missing OR None, use 'z-'"
        approach_direction = payload.get("place_approach") or "z-"

        # This says: "Look for distance, if missing/None, use 0.02"
        approach_dist = payload.get("place_approach_distance_m") or 0.02

        # 2. Generate the offset vector
        place_approach_offset = self._approach_offset(approach_direction, approach_dist)

        place_approach_pose = self._get_approach_pose(place_pose, place_approach_offset)
        place_safe_pose = self._get_safe_pose(place_approach_pose)
        
       
        steps.extend([
            ("place_movel_to_safe", place_safe_pose),
            ("place_movel_to_approach", place_approach_pose),
            ("place_movel_to_final", place_pose),
            ("place_gripper_open", float(payload.get("place_gripper", 80.0))),
            ("place_movel_retreat_to_approach", place_approach_pose),
            ("place_movel_retreat_to_safe", place_safe_pose),
            ("place_movej_inital_pose", INITIAL_POSE)
        ])

        return steps

    @staticmethod
    def _approach_offset(direction: str, distance: float) -> np.ndarray:
        mapping = {"x+": [distance,0,0], "x-": [-distance,0,0], "y+": [0,distance,0], "y-": [0,-distance,0], "z+": [0,0,-distance], "z-": [0,0,distance]}
        return np.array(mapping.get(direction, [0,0,distance]))

    @staticmethod
    def _get_safe_pose(base_pose: List[float]) -> List[float]:
        safe_pose = base_pose.copy()
        safe_pose[2] = SAFE_Z
        return safe_pose

    @staticmethod
    def _get_approach_pose(base_pose: List[float], offset: np.ndarray) -> List[float]:
        approach_pose = base_pose.copy()
        approach_pose[0] += offset[0]
        approach_pose[1] += offset[1]
        approach_pose[2] += offset[2]
        return approach_pose

    @staticmethod
    def _format_pose(pose: List[float]) -> str:
        return (f"x={pose[0]:.3f}, y={pose[1]:.3f}, z={pose[2]:.3f}, "
                f"rx={pose[3]:.3f}, ry={pose[4]:.3f}, rz={pose[5]:.3f}")

