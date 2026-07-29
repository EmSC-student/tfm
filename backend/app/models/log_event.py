from datetime import datetime
from typing import Dict, Any, Optional

from pydantic import BaseModel

from app.models.participant import Participant


class LogEvent(BaseModel):
    participant: Participant
    event_type: str
    timestamp: datetime
    duration_s: float
    actor: str
    task_name: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

    class Config:
        populate_by_name = True