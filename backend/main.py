import logging
import sys

import psutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.staticfiles import StaticFiles

from app.api.v1.endpoints.logging_routes import LoggingRoutes
from app.api.v1.endpoints.participant_routes import ParticipantRoutes
from app.api.v1.endpoints.robot_routes import RobotRoutes
from app.core.config import DEBUG, ROBOT_CONNECTED
from app.models.participant import Participant
from app.services.robot_service import RobotService, RobotAdapter
from app.services.participant_service import ParticipantService
from app.services.orchestrator_service import OrchestrationEngine
from app.services.logging_service import LoggingService
from app.api.v1.endpoints.orchestration_routes import set_orchestration_engine, router as orchestration_router

from logging.handlers import RotatingFileHandler
import os
from app.services.ergonomics_service import ErgonomicsService
from app.api.v1.endpoints.ergonomics_routes import router as ergonomics_router, set_ergonomics_service
from app.services.session_service import SessionService
from app.api.v1.endpoints.session_routes import router as session_router, set_session_service

from app.services.ergonomics_assignment_service import ErgonomicsAssignmentService
from app.api.v1.endpoints.assignment_routes import (
    router as assignment_router,
    set_assignment_service,
    set_orchestration_engine_ref,
)

from app.services.persistence_service import PersistenceService
from app.api.v1.endpoints.ergonomics_routes import (
    set_persistence_service,
    set_session_service_ref,
)

from app.services.robot_timing_service import RobotTimingService
from app.services.time_allocation_service import TimeAllocationService
from app.api.v1.endpoints.time_allocation_routes import (
    router as time_allocation_router,
    set_time_allocation_service,
    set_robot_timing_service,
    set_orchestration_engine_ref as set_time_orch_ref,
    set_logging_service_ref as set_time_log_ref,
)
# Create logs directory
os.makedirs("logs", exist_ok=True)

# Configure logging
log_formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

# Console handler: keep terminal output readable by showing only event-level messages
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(log_formatter)

# File handler with rotation
file_handler = RotatingFileHandler(
    "logs/app.log",
    maxBytes=10_000_000,  # 10 MB
    backupCount=5,
    encoding='utf-8'
)
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(log_formatter)

# Root logger configuration
root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
root_logger.addHandler(console_handler)
root_logger.addHandler(file_handler)


app = FastAPI(title="Task Allocation System with Orchestration", debug=DEBUG)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services (EINMAL!)
if ROBOT_CONNECTED:
    robot_adapter = RobotAdapter(mode="live")
else:
    robot_adapter = RobotAdapter(mode="sim")

# Erst Logging und Robot-Service + Orchestrator erstellen
start_participant = Participant(participant_id="test_participant", participant_mode="not relevant")
logging_service = LoggingService(None)  # ParticipantService wird gleich nachgereicht
logging_service.start_participant_session()
robot_service = RobotService(robot_adapter=robot_adapter, logging_service=logging_service)
orchestration_engine = OrchestrationEngine(robot_service=robot_service, logging_service=logging_service)

ergonomics_service = ErgonomicsService(fps_target=15)
set_ergonomics_service(ergonomics_service)
session_service = SessionService(logging_service=logging_service)
set_session_service(session_service)
orchestration_engine.session_service = session_service
assignment_service = ErgonomicsAssignmentService(log_dir="log_files")
set_assignment_service(assignment_service)
set_orchestration_engine_ref(orchestration_engine)
from app.api.v1.endpoints.ergonomics_routes import set_logging_service
set_logging_service(logging_service)
persistence_service = PersistenceService(output_dir="experiment_data")
set_persistence_service(persistence_service)
set_session_service_ref(session_service)
session_service._persistence_service = persistence_service
# ParticipantService jetzt MIT Referenz auf OrchestrationEngine erstellen
participant_service = ParticipantService(start_participant, orchestration_engine=orchestration_engine)
participant_service.session_service = session_service
# LoggingService über den tatsächlichen ParticipantService informieren (falls intern benötigt)
logging_service.participant_service = participant_service

# Nach der Service-Initialisierung
robot_router = RobotRoutes(robot_service).get_router()
participant_router = ParticipantRoutes(participant_service, logging_service).get_router()
logging_router = LoggingRoutes(logging_service).get_router()
app.include_router(robot_router, prefix="/api/v1", tags=["robot"])
app.include_router(participant_router, prefix="/api/v1", tags=["participant"])
app.include_router(logging_router, prefix="/api/v1", tags=["log"])

robot_timing_service  = RobotTimingService(times_file="robot_task_times.json")
time_allocation_service = TimeAllocationService()
set_time_allocation_service(time_allocation_service)
set_robot_timing_service(robot_timing_service)
set_time_orch_ref(orchestration_engine)
set_time_log_ref(logging_service)

# Set the engine in the routes
set_orchestration_engine(orchestration_engine)

# Include routers
app.include_router(orchestration_router, prefix="/api/v1", tags=["orchestration"])
app.include_router(ergonomics_router, prefix="/api/v1", tags=["ergonomics"])
app.include_router(session_router, prefix="/api/v1", tags=["session"])
app.include_router(assignment_router, prefix="/api/v1", tags=["ergonomics-assignment"])
app.include_router(time_allocation_router, prefix="/api/v1", tags=["time-allocation"])

# Absoluten Pfad zum 'static'-Ordner bestimmen
base_dir = os.path.dirname(os.path.abspath(__file__))
static_dir = os.path.join(base_dir, "static")

# Static mounten: liefert Dateien unter /static/*
app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "ok"}

@app.on_event("startup")
def startup_robot():
    # Avoid starving the robot connection threads with an overly aggressive real-time priority.
    try:
        p = psutil.Process(os.getpid())
        if sys.platform == "win32":
            p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            try:
                os.sched_setscheduler(0, os.SCHED_OTHER, os.sched_param(0))
            except Exception:
                pass
        logging.info("🧵 Process priority adjusted for more stable runtime behavior.")
    except Exception as e:
        logging.warning(f"⚠️ Could not adjust process priority: {e}")

    if ROBOT_CONNECTED:
        logging.info("🚀 Initializing robot connection...")
        result = robot_adapter.initialize_robot()
        logging.info(f"Robot init result: {result}")
    try:
        preloaded = orchestration_engine.ensure_tasks_loaded_on_start()
        logging.info(f"📦 Preloaded tasks on startup: {preloaded}")
    except Exception as e:
        logging.warning(f"⚠️ Could not preload tasks on startup: {e}")
    try:
        restored = orchestration_engine.load_persisted_on_start()
        logging.info(f"♻️ Orchestration restored on startup: {restored}")
    except Exception as e:
        logging.warning(f"⚠️ Could not restore orchestration state on startup: {e}")

@app.on_event("shutdown")
def shutdown_robot():   
    logging.info("🛑 Shutting down robot connection...")

    try:
        robot_service.disconnect()
        logging.info("✅ Robot connection closed")
    except Exception as e:
        logging.error(f"❌ Failed to close robot connection: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
