from typing import List

from pydantic import BaseModel

from app.models.task_record import TaskRecord


class SaveRequest(BaseModel):
    participantId: str
    allocationTime: int
    startTime: int
    finishTime: int
    tasks: List[TaskRecord]