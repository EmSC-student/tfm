from fastapi import APIRouter, HTTPException

from app.models.participant import Participant
from app.services.logging_service import LoggingService
from app.services.participant_service import ParticipantService


class ParticipantRoutes:
    def __init__(self, participant_service: ParticipantService, logging_service: LoggingService):
        self.participant_service = participant_service
        self.logging_service = logging_service
        self.router = APIRouter()
        self._setup_routes()

    def _setup_routes(self):
        @self.router.post("/participant/update")
        def update_participant(participant: Participant) -> Participant:
            """Update participant information and log the change"""
            try:
                updated = self.participant_service.update_participant(participant)
                self.logging_service.log_user_action(
                    task_name="participant_updated",
                    details={"mode": participant.participant_mode}
                )
                return updated
            except Exception as e:
                raise HTTPException(status_code=500, detail=str(e))

        @self.router.get("/participant/current")
        def get_current_participant() -> Participant:
            """Get current participant information"""
            participant = self.participant_service.get_participant()
            if not participant:
                raise HTTPException(status_code=404, detail="No active participant")
            return participant

    def get_router(self):
        return self.router