import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
import asyncio
import json
import os

_logging_service = None

def set_logging_service(svc):
    global _logging_service
    _logging_service = svc
from app.services.ergonomics_service import ErgonomicsService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ergonomics", tags=["ergonomics"])

_persistence_service = None

def set_persistence_service(svc):
    global _persistence_service
    _persistence_service = svc

_session_service = None

def set_session_service_ref(svc):
    global _session_service
    _session_service = svc

# Instancia global (se inicializa desde main.py)
_ergonomics_service: Optional[ErgonomicsService] = None


def set_ergonomics_service(svc: ErgonomicsService):
    global _ergonomics_service
    _ergonomics_service = svc


def get_service() -> ErgonomicsService:
    if _ergonomics_service is None:
        raise HTTPException(status_code=503, detail="Ergonomics service not initialized")
    return _ergonomics_service


# ── Modelos ──────────────────────────────────

class StartCameraRequest(BaseModel):
    camera_lateral: int = 0
    camera_frontal: Optional[int] = None

class TaskRequest(BaseModel):
    task_id: str

class CalibrationStartRequest(BaseModel):
    participant_id: Optional[str] = None
    warmup_s: float = 5.0

# ── Endpoints REST ───────────────────────────

@router.post("/start-cameras")
def start_cameras(req: StartCameraRequest):
    """Inicia la captura de cámaras."""
    svc = get_service()
    try:
        svc.start(camera_lateral=req.camera_lateral, camera_frontal=req.camera_frontal)
        return {"status": "started", "lateral": req.camera_lateral, "frontal": req.camera_frontal}
    except RuntimeError as e:
        logger.error(f"❌ Error iniciando cámaras: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        logger.error(f"❌ Error inesperado iniciando cámaras: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stop-cameras")
def stop_cameras():
    """Detiene la captura de cámaras."""
    svc = get_service()
    svc.stop()
    return {"status": "stopped"}


@router.get("/latest")
def get_latest():
    """Devuelve el último resultado de ergonomía calculado."""
    svc = get_service()
    return svc.get_latest()

@router.post("/calibration/start")
def calibration_start(req: CalibrationStartRequest):
    """
    Inicia la calibración con fase de calentamiento.
    warmup_s: segundos de espera antes de empezar a capturar (default 5).
    """
    svc = get_service()
    svc.start_calibration(
        participant_id=req.participant_id,
        warmup_s=req.warmup_s
    )
    return {
        "status":   "started",
        "warmup_s": req.warmup_s,
        "capture_s": 5.0,
        "total_s":  req.warmup_s + 5.0,
        "message":  "Ponte erguido con brazos relajados. La captura comenzará en "
                    f"{int(req.warmup_s)} segundos."
    }


@router.post("/calibration/finish")
def calibration_finish():
    """Para la calibración y guarda el perfil del participante."""
    svc = get_service()
    result = svc.finish_calibration()
    return result


@router.get("/calibration/status")
def calibration_status():
    """Devuelve el estado actual con fase y progreso."""
    svc = get_service()
    return svc.get_calibration_status()

@router.post("/calibration/load/{participant_id}")
def calibration_load(participant_id: str):
    """
    Carga el perfil de calibración guardado de un participante.
    Útil al inicio de cada secuencia para no tener que recalibrar.
    """
    svc = get_service()
    loaded = svc.load_calibration_profile(participant_id)
    if loaded:
        status = svc.get_calibration_status()
        return {
            "status":           "loaded",
            "participant_id":   participant_id,
            "reference_angles": status["reference_angles"],
        }
    return {
        "status":         "not_found",
        "participant_id": participant_id,
        "message":        "No se encontró perfil de calibración para este participante."
    }

@router.get("/calibration/profiles")
def list_calibration_profiles():
    """Lista todos los perfiles de calibración guardados."""
    svc = get_service()
    import glob
    files = glob.glob(os.path.join(svc._calibration_dir, "calibration_*.json"))
    profiles = []
    for f in files:
        try:
            with open(f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                profiles.append({
                    "participant_id":  data.get("participant_id"),
                    "timestamp":       data.get("timestamp"),
                    "frames_used":     data.get("frames_used"),
                    "reference_angles": data.get("reference_angles"),
                })
        except Exception:
            pass
    return {"profiles": profiles, "count": len(profiles)}

@router.post("/task/start")
def start_task(req: TaskRequest):
    """
    Inicia la medición de tiempo ergonómico para una tarea.
    Llamar cuando el usuario pulse 'Comenzar tarea'.
    """
    svc = get_service()
    svc.start_task(req.task_id)
    return {"status": "ok", "task_id": req.task_id}


@router.post("/task/stop")
def stop_task():
    """
    Para la medición y devuelve el resumen de tiempos por nivel de riesgo.
    Llamar cuando el usuario pulse 'Finalizar tarea'.
    """
    svc = get_service()
    result = svc.stop_task()

    if result:
        # Guardar en log JSONL
        if _logging_service is not None:
            try:
                _logging_service.log_ergonomics_summary(
                    task_name   = result.get("task_id", "unknown"),
                    elapsed_s   = result.get("duration_s", 0),
                    reba_time_s = result.get("reba_time_s", {}),
                    rula_time_s = result.get("rula_time_s", {}),
                )
            except Exception as e:
                logger.warning(f"No se pudo guardar el log ergonómico: {e}")

        # Guardar en CSV de persistencia
        if _persistence_service is not None:
            try:
                # Obtener modo y secuencia actuales del session_service
                mode     = ""
                sequence = 0
                if _session_service is not None:
                    status   = _session_service.get_status()
                    mode     = status.get("mode", "")
                    sequence = status.get("sequence", 0)

                # Obtener participant_id del logging_service
                participant_id = "unknown"
                if _logging_service is not None:
                    try:
                        p = _logging_service.participant_service.current_participant
                        participant_id = p.participant_id or "unknown"
                    except Exception:
                        pass

                _persistence_service.save_task_result(
                    participant_id   = participant_id,
                    mode             = mode,
                    sequence         = sequence,
                    task_id          = result.get("task_id", "unknown"),
                    actor            = "HUMAN1",
                    duration_s       = result.get("duration_s", 0),
                    reba_time_s      = result.get("reba_time_s", {}),
                    rula_time_s      = result.get("rula_time_s", {}),
                )
            except Exception as e:
                logger.warning(f"No se pudo guardar en CSV: {e}")

    return result


@router.get("/task/{task_id}/summary")
def task_summary(task_id: str):
    """Devuelve el resumen acumulado de una tarea (sin pararla)."""
    svc = get_service()
    return svc.get_task_summary(task_id)


@router.get("/tasks/all-summaries")
def all_summaries():
    """Devuelve todos los resúmenes de todas las tareas medidas."""
    svc = get_service()
    return svc.get_all_task_summaries()


# ── Stream de imagen MJPEG ───────────────────

async def _mjpeg_generator_async(request: Request, get_frame_fn):
    """
    Generador asíncrono elástico de stream MJPEG.
    Evita de forma absoluta retener el flujo si el hardware de la cámara o 
    MediaPipe experimentan micro-congelamientos.
    """
    loop = asyncio.get_event_loop()
    
    while True:
        # Si el usuario cambia de sección o cierra, liberamos de inmediato
        if await request.is_disconnected():
            break

        try:
            # Forzamos una ejecución en hilo secundario ultra-rápida sin bloqueo
            frame = await asyncio.wait_for(
                loop.run_in_executor(None, get_frame_fn),
                timeout=0.05  # Tiempo límite estricto
            )
            
            if frame is None:
                # Si la cámara está ocupada o parpadeó, dejamos respirar 
                # al Event Loop para que la UI responda a los clics (Next)
                await asyncio.sleep(0.03)
                continue

            # Transmitir el frame mjpeg si todo es correcto
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            )
            
            # Control de refresco estándar
            await asyncio.sleep(0.04)

        except asyncio.TimeoutError:
            # Si el hilo síncrono de OpenCV no respondió a tiempo, 
            # saltamos el frame de inmediato liberando la cola de FastAPI
            await asyncio.sleep(0.02)
            continue
            
        except Exception as e:
            logger.error(f"💥 Error crítico en streaming: {e}")
            await asyncio.sleep(0.1)


@router.get("/stream/lateral")
async def stream_lateral(request: Request):
    """Stream MJPEG de la cámara lateral con esqueleto y scores."""
    svc = get_service()
    return StreamingResponse(
        _mjpeg_generator_async(request, svc.get_frame_lateral),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


@router.get("/stream/frontal")
async def stream_frontal(request: Request):
    """Stream MJPEG de la cámara frontal con esqueleto y scores."""
    svc = get_service()
    return StreamingResponse(
        _mjpeg_generator_async(request, svc.get_frame_frontal),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )


# ── WebSocket (datos en tiempo real) ─────────

@router.websocket("/ws")
async def websocket_ergonomics(websocket: WebSocket):
    """
    WebSocket que envía el resultado de ergonomía cada ~100ms.
    El frontend se conecta aquí para mostrar los datos en tiempo real.
    """
    await websocket.accept()
    svc = get_service()
    logger.info("🔌 Cliente WebSocket de ergonomía conectado")

    try:
        while True:
            data = svc.get_latest()

            # Convertir colores de tupla a lista para JSON
            if "reba" in data and "color_riesgo" in data.get("reba", {}):
                data["reba"]["color_riesgo"] = list(data["reba"]["color_riesgo"])
            if "rula" in data and "color_riesgo" in data.get("rula", {}):
                data["rula"]["color_riesgo"] = list(data["rula"]["color_riesgo"])

            await websocket.send_text(json.dumps(data))
            await asyncio.sleep(0.1)   # 10 actualizaciones por segundo

    except WebSocketDisconnect:
        logger.info("🔌 Cliente WebSocket de ergonomía desconectado")
    except Exception as e:
        logger.error(f"❌ Error en WebSocket de ergonomía: {e}")
    finally:
        # No detenemos la captura aquí: las desconexiones temporales del cliente
        # no deberían apagar la cámara de forma aleatoria.
        logger.debug("🔌 Finalizado el flujo websocket de ergonomía")