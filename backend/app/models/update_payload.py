from pydantic import BaseModel


class UpdatePayload(BaseModel):
    actor: str