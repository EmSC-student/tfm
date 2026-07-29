from fastapi import APIRouter, HTTPException

from app.models.log_event import LogEvent
from app.services.logging_service import LoggingService, logger


class LoggingRoutes:
    def __init__(self, logging_service: LoggingService):
        self.logging_service = logging_service
        self.router = APIRouter()
        self._setup_routes()

    def _setup_routes(self):
        @self.router.post("/log/action")
        async def log_action(log_event: LogEvent):
            """Log a user action"""
            logger.debug(f"Logging action: {log_event.task_name}")
            try:
                self.logging_service.log_user_action(
                    task_name=log_event.task_name,
                    details=log_event.details
                )
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

    def get_router(self):
        return self.router