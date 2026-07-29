"""
Endpoints REST para la gestión de la sesión experimental.
"""

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from app.services.session_service import SessionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/session", tags=["session"])

_session_service: Optional[SessionService] = None


def set_session_service(svc: SessionService):
    global _session_service
    _session_service = svc


def get_service() -> SessionService:
    if _session_service is None:
        raise HTTPException(status_code=503, detail="Session service not initialized")
    return _session_service


class SetModeRequest(BaseModel):
    mode: str


@router.get("/status")
def get_session_status():
    """Estado actual de la sesión (modo, secuencia, bloque)."""
    return get_service().get_status()


@router.post("/mode")
def set_mode(req: SetModeRequest):
    """Establece el modo experimental."""
    svc = get_service()
    ok = svc.set_mode(req.mode)
    if not ok:
        raise HTTPException(
            status_code=400,
            detail="No se puede cambiar el modo mientras hay un bloque en curso"
        )
    return svc.get_status()


@router.post("/start")
def start_block():
    """
    Inicia el bloque actual (equivalente a pulsar Start).
    Empieza en Secuencia 1 y avanzará automáticamente.
    """
    svc = get_service()
    ok = svc.start_block()
    if not ok:
        raise HTTPException(status_code=400, detail="Bloque ya en curso")
    return svc.get_status()


@router.post("/advance")
def advance_sequence():
    """
    Avanza a la siguiente secuencia (llamado internamente por el orquestador).
    También puede llamarse manualmente si es necesario.
    """
    svc = get_service()
    has_more = svc.advance_sequence()
    return {**svc.get_status(), "has_more_sequences": has_more}


@router.post("/reset")
def reset_session():
    """Reinicia la sesión completamente."""
    svc = get_service()
    svc.reset()
    return {"status": "reset", **svc.get_status()}