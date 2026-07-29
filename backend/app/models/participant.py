from typing import Optional

from pydantic import BaseModel


class Participant(BaseModel):
    participant_id: Optional[str] = None
    participant_mode: Optional[str] = "not relevant"
