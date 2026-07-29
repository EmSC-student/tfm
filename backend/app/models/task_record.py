from pydantic import BaseModel


class TaskRecord(BaseModel):
    taskName: str
    allocationValue: int
