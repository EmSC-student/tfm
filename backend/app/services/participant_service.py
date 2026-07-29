import logging
from typing import Optional

from app.models.participant import Participant
from app.services.orchestrator_service import OrchestrationEngine

logger = logging.getLogger(__name__)


class ParticipantService:
    """Service for managing participant state and information"""

    def __init__(
        self,
        start_participant: Optional[Participant] = None,
        orchestration_engine: Optional[OrchestrationEngine] = None,
    ):
        self.current_participant: Optional[Participant] = start_participant
        self.orchestration_engine: Optional[OrchestrationEngine] = orchestration_engine

    def update_participant(self, participant: Participant) -> Participant:
        """Update participant information"""
        self.current_participant = participant
        logger.info(f"✅ Participant {participant.participant_id} updated: mode={participant.participant_mode}")

        mode = participant.participant_mode
        if self.orchestration_engine is not None and mode is not None:
            try:
                result = self.orchestration_engine.update_task_actors_for_mode(mode)
                logger.info(
                    "[PARTICIPANT] Applied mode '%s' to tasks: %s", mode, result
                )
            except Exception as e:
                logger.error(
                    f"[PARTICIPANT] Failed to update task actors for mode '{mode}': {e}",
                    exc_info=True,
                )
        # Sincronizar participant_id con el session service
        if hasattr(self, 'session_service') and self.session_service is not None:
            self.session_service.set_participant_id(participant.participant_id or "")
        return participant

    def get_participant(self) -> Optional[Participant]:
        """Get current participant"""
        return self.current_participant

    def get_participant_id(self) -> Optional[str]:
        """Get current participant ID"""
        return self.current_participant.participant_id if self.current_participant else None

    def get_participant_mode(self) -> Optional[str]:
        """Get current participant mode"""
        return self.current_participant.participant_mode if self.current_participant else None