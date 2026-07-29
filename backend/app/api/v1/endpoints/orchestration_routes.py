import logging
from fastapi import APIRouter, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Dict, Any, List
import json

from app.models.update_payload import UpdatePayload
from app.services.orchestrator_service import OrchestrationEngine

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orchestration", tags=["orchestration"])

# Global orchestration engine (initialized in main.py)
orchestration_engine: OrchestrationEngine = None


def set_orchestration_engine(engine: OrchestrationEngine):
    """Setter for the orchestration engine"""
    global orchestration_engine
    orchestration_engine = engine


class TaskPayload(BaseModel):
    tasks: List[Dict[str, Any]]
    boards: Dict[str, Dict[str, Any]]


@router.post("/load-tasks")
async def load_tasks(payload: TaskPayload):
    """Load tasks from JSON payload"""
    try:
        orchestration_engine.load_tasks_from_json(payload.dict())
        return {"status": "success", "message": "Tasks loaded", "task_count": len(orchestration_engine.tasks)}
    except Exception as e:
        logger.error(f"❌ Error loading tasks: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/upload-tasks")
async def upload_tasks(file: UploadFile = File(...)):
    """Upload tasks from JSON file"""
    try:
        content = await file.read()
        tasks_data = json.loads(content)
        orchestration_engine.load_tasks_from_json(tasks_data)
        return {"status": "success", "message": "Tasks uploaded", "task_count": len(orchestration_engine.tasks)}
    except Exception as e:
        logger.error(f"❌ Error uploading tasks: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/upload-tasks-csv")
async def upload_tasks_csv(tasks_file: UploadFile = File(...), boards_file: UploadFile = File(...)):
    """Upload tasks and boards from separate CSV files"""
    try:
        tasks_content = (await tasks_file.read()).decode('utf-8')
        boards_content = (await boards_file.read()).decode('utf-8')

        orchestration_engine.load_tasks_from_csv(tasks_content, boards_content)

        return {
            "status": "success",
            "message": "Tasks and boards loaded from CSV",
            "task_count": len(orchestration_engine.tasks),
            "board_count": len(orchestration_engine.boards)
        }
    except Exception as e:
        logger.error(f"❌ Error uploading CSV files: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/start")
async def start_orchestration():
    """Start orchestration"""
    try:
        try:
            created = orchestration_engine.ensure_tasks_loaded_on_start()
            if not orchestration_engine.tasks:
                raise HTTPException(status_code=400, detail="No tasks loaded")
            logger.info(f"[ORC] Start: tasks loaded ({created} preloaded)")
        except Exception as preload_err:
            logger.warning(f"[ORC] Preload on start failed: {preload_err}")

        # Limpiar sequence_finished para que el frontend no lo dispare de nuevo
        if orchestration_engine.session_service is not None:
            orchestration_engine.session_service.clear_sequence_finished()

        orchestration_engine.start()
        return {"status": "started"}
    except Exception as e:
        logger.error(f"Error starting orchestration: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/stop")
async def stop_orchestration():
    """Stop orchestration"""
    orchestration_engine.running = False
    return {"status": "stopped"}


@router.post("/pause")
async def pause_orchestration():
    """Pause orchestration - active tasks continue, new tasks are blocked"""
    try:
        result = orchestration_engine.pause()
        return result
    except Exception as e:
        logger.error(f"❌ Error pausing orchestration: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/resume")
async def resume_orchestration():
    """Resume orchestration - blocked tasks start executing"""
    try:
        result = orchestration_engine.resume()
        return result
    except Exception as e:
        logger.error(f"❌ Error resuming orchestration: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/get-execution-state")
async def get_status():
    """Get orchestration status"""
    return orchestration_engine.get_status()


@router.get("/crash-status")
async def get_crash_status():
    """Get current crash status - check if robot crashed"""
    try:
        crashed_task_id = orchestration_engine.get_crashed_task()

        if crashed_task_id:
            task = orchestration_engine.tasks.get(crashed_task_id)
            return {
                "crashed": True,
                "crashed_task_id": crashed_task_id,
                "task_description": task.description if task else "Unknown",
                "message": "Robot crashed - waiting for user confirmation to retry"
            }
        else:
            return {
                "crashed": False,
                "message": "No crashes detected"
            }
    except Exception as e:
        logger.error(f"❌ Error getting crash status: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/confirm-crash-recovery")
async def confirm_crash_recovery():
    """User confirms crash recovery - gripper holds, task continues"""
    try:
        crashed_task_id = orchestration_engine.get_crashed_task()

        if not crashed_task_id:
            raise HTTPException(status_code=400, detail="No crashed task to recover")

        task = orchestration_engine.tasks[crashed_task_id]

        logger.info(f"👤 User confirmed crash recovery for task {crashed_task_id}")
        logger.info(f"🤖 Gripper holding position - restarting task execution...")

        success = orchestration_engine.retry_task_without_restart(task)

        if success:
            return {
                "status": "success",
                "message": f"Task {crashed_task_id} recovered and completed"
            }
        else:
            return {
                "status": "failed",
                "message": f"Task {crashed_task_id} recovery failed"
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Error confirming crash recovery: {e}")
        raise HTTPException(status_code=500, detail=str(e))

class ApplyModeRequest(BaseModel):
    mode: str

@router.post("/apply-mode")
async def apply_mode(req: ApplyModeRequest):
    """Aplica el modo al orquestador — reasigna actores según el modo."""
    try:
        result = orchestration_engine.update_task_actors_for_mode(req.mode)
        return result
    except Exception as e:
        logger.error(f"Error aplicando modo: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/confirm-human-task/{task_id}")
async def confirm_human_task(task_id: str):
    """Confirm a human task - only if orchestration is running"""
    if orchestration_engine.is_paused():
        raise HTTPException(status_code=400, detail="Cannot confirm tasks while orchestration is paused")

    if orchestration_engine.human_handler.confirm_task(task_id):
        return {"status": "confirmed", "task_id": task_id}
    raise HTTPException(status_code=404, detail=f"Task {task_id} not found")

@router.get("/pending-tasks/{human_id}")
def get_pending_tasks(human_id: str):
    """Get pending tasks for a human (includes diagnostics when empty)."""
    info = orchestration_engine.human_handler.get_pending_tasks(human_id)

    # Only add URLs for actual pending items
    for p in info.get("pending", []):
        p["instruction_image_url"] = orchestration_engine.build_instruction_image_url(p.get("instruction_image"))
        p["piece_image_url"] = orchestration_engine.build_piece_image_url(p.get("piece_image"))
    return info

@router.patch("/tasks/{task_id}/actor")
async def update_task_actor(task_id: str, payload: UpdatePayload):
    """Update task actor assignment"""
    try:
        result = orchestration_engine.update_task_actor(task_id, payload.actor)
        return result
    except Exception as e:
        logger.error(f"❌ Error updating task actor: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/tasks")
async def get_all_tasks():
    """Get overview of all tasks"""
    try:
        result = orchestration_engine.get_all_tasks()
        return result
    except Exception as e:
        logger.error(f"❌ Error getting tasks overview: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reset")
async def reset_orchestration():
    """Reset orchestration engine completely - clear all tasks and boards"""
    try:
        orchestration_engine.reset()
        logger.info("🔄 Orchestration engine reset")
        return {"status": "success", "message": "Orchestration completely reset"}
    except Exception as e:
        logger.error(f"❌ Error resetting orchestration: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/reset-for-next-run")
async def reset_for_next_run():
    """Reset only task states - keep tasks and boards loaded for next run"""
    try:
        orchestration_engine.reset_for_next_run()
        logger.info("🔄 Reset for next run - tasks reloaded")
        return {"status": "success", "message": "Reset for next run - tasks ready"}
    except Exception as e:
        logger.error(f"❌ Error resetting for next run: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/robot-targets")
async def get_robot_targets():
    """Get all pick and place targets for all robot tasks."""
    return orchestration_engine.get_all_robot_task_targets()


@router.post("/assignment/start")
async def start_assignment_timing():
    """Start tracking how long the task assignment/setup phase takes."""
    try:
        return orchestration_engine.start_assignment_timing()
    except Exception as e:
        logger.error(f"❌ Error starting assignment timing: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/assignment/status")
async def get_assignment_status():
    """Get current status of assignment timing (in progress and duration)."""
    try:
        return orchestration_engine.get_assignment_timing()
    except Exception as e:
        logger.error(f"❌ Error getting assignment status: {e}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/assignment/stop")
async def stop_assignment_timing():
    """Stop assignment timing and record the final duration."""
    try:
        return orchestration_engine.stop_assignment_timing()
    except Exception as e:
        logger.error(f"❌ Error stopping assignment timing: {e}")
        raise HTTPException(status_code=400, detail=str(e))
