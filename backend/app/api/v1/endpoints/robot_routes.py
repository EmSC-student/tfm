import threading
from fastapi import APIRouter, Request


class RobotRoutes:
    def __init__(self, robot_service):
        self.robot_service = robot_service
        self.init_lock = threading.Lock()
        self.router = APIRouter()
        self._setup_routes()

    def _setup_routes(self):
        @self.router.get("/robot/state")
        async def robot_state():
            """Returns combined robot + orchestrator status"""
            return self.robot_service.get_state()

        @self.router.get("/robot/message")
        def get_robot_message():
            """Return current messages from robot service"""
            message = getattr(self.robot_service, "robot_message", "")
            execution_message = getattr(self.robot_service, "execution_message", "")
            print(f"🔍 Robot message endpoint called, returning: message='{message}', executionMessage='{execution_message}'")
            return {"message": message, "executionMessage": execution_message}

        @self.router.post("/robot/start")
        async def start_robot_tasks(request: Request):
            """Trigger robot task execution"""
            self.robot_service.start_processing()
            return {"status": "started"}

        @self.router.post("/robot/restart")
        async def reset_robot():
            """Reset robot execution"""
            return self.robot_service.restart_robot()

        @self.router.get("/robot/state_detail")
        async def state_robot_detail():
            """Return detailed live robot status"""
            with self.init_lock:
                return self.robot_service.get_robot_status()

        @self.router.post("/robot/initialize")
        async def initialize_robot():
            """Initialize robot (thread-safe)"""
            with self.init_lock:
                return self.robot_service.initialize_robot()

        @self.router.post("/robot/reset_error")
        async def reset_error():
            """Reset robot error (thread-safe)"""
            with self.init_lock:
                return self.robot_service.reset_error()

        @self.router.get("/robot/pending-tasks")
        def get_pending_tasks():
            """Get pending tasks for a human (includes diagnostics when empty)."""
            info = self.robot_service.get_pending_tasks()

            return info

    def get_router(self):
        return self.router