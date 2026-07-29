import logging
import threading
import time
from typing import Dict, Any, Optional, List
import numpy as np
import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

logger = logging.getLogger(__name__)

import json

# ──────────────────────────────────────────────
# Importar módulos de ergonomía ya existentes
# ──────────────────────────────────────────────
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from angulos import (
    angulo_tronco_vertical,
    angulo_cuello,
    angulo_brazo_tronco,
    angulo_antebrazo,
    angulo_muneca,
)
from reba import calcular_reba_completo
from repeticiones import DetectorRepeticiones, FiltroAngulos


# ──────────────────────────────────────────────
# RULA — puntuaciones simplificadas (tren superior)
# ──────────────────────────────────────────────

def _puntuacion_rula_brazo(angulo: float) -> int:
    a = abs(angulo)
    if a < 20:   return 1
    if a < 45:   return 2
    if a < 90:   return 3
    return 4

def _puntuacion_rula_antebrazo(angulo: float) -> int:
    a = abs(angulo)
    if 60 <= a <= 100: return 1
    return 2

def _puntuacion_rula_muneca(angulo: float) -> int:
    return 1 if abs(angulo) <= 15 else 2

def _puntuacion_rula_cuello(angulo: float) -> int:
    if angulo < 0:    return 4
    if angulo <= 10:  return 1
    if angulo <= 20:  return 2
    return 3

def _puntuacion_rula_tronco(angulo: float) -> int:
    a = abs(angulo)
    if a < 10:  return 1
    if a < 20:  return 2
    if a < 60:  return 3
    return 4

# Tabla C de RULA (brazo+antebrazo+muñeca vs cuello+tronco)
_RULA_TABLA_C = [
    [1, 2, 3, 3, 4, 5, 5],
    [2, 2, 3, 4, 4, 5, 5],
    [3, 3, 3, 4, 4, 5, 6],
    [3, 3, 3, 4, 5, 6, 6],
    [4, 4, 4, 5, 6, 7, 7],
    [4, 4, 5, 6, 6, 7, 7],
    [5, 5, 6, 6, 7, 7, 7],
    [5, 5, 6, 7, 7, 7, 7],
]

def calcular_rula(ang_tronco, ang_cuello, ang_brazo, ang_antebrazo, ang_muneca) -> Dict[str, Any]:
    """Calcula score RULA simplificado para el tren superior."""
    s_brazo      = _puntuacion_rula_brazo(ang_brazo)
    s_antebrazo  = _puntuacion_rula_antebrazo(ang_antebrazo)
    s_muneca     = _puntuacion_rula_muneca(ang_muneca)
    s_cuello     = _puntuacion_rula_cuello(ang_cuello)
    s_tronco     = _puntuacion_rula_tronco(ang_tronco)

    # Grupo A: brazo + antebrazo + muñeca → puntuación tabla A (1–8)
    score_A = min(s_brazo + s_antebrazo + s_muneca - 2, 8)
    score_A = max(1, score_A)

    # Grupo B: cuello + tronco → puntuación tabla B (1–7)
    score_B = min(s_cuello + s_tronco - 1, 7)
    score_B = max(1, score_B)

    # Tabla C
    score_rula = _RULA_TABLA_C[score_A - 1][score_B - 1]

    if score_rula <= 2:
        nivel, color = "Aceptable",        (0, 200, 0)
    elif score_rula <= 4:
        nivel, color = "Investigar",       (0, 200, 255)
    elif score_rula <= 6:
        nivel, color = "Cambiar pronto",   (0, 100, 255)
    else:
        nivel, color = "Cambiar ya",       (0, 0, 255)

    return {
        "score_rula":   score_rula,
        "nivel_riesgo": nivel,
        "color_riesgo": color,
        "s_brazo":      s_brazo,
        "s_antebrazo":  s_antebrazo,
        "s_muneca":     s_muneca,
        "s_cuello":     s_cuello,
        "s_tronco":     s_tronco,
        "score_A":      score_A,
        "score_B":      score_B,
    }


# ──────────────────────────────────────────────
# Índices de landmarks de MediaPipe Pose
# ──────────────────────────────────────────────
MP_NOSE          = 0
MP_LEFT_EAR      = 7
MP_RIGHT_EAR     = 8
MP_LEFT_SHOULDER = 11
MP_RIGHT_SHOULDER= 12
MP_LEFT_ELBOW    = 13
MP_RIGHT_ELBOW   = 14
MP_LEFT_WRIST    = 15
MP_RIGHT_WRIST   = 16
MP_LEFT_HIP      = 23
MP_RIGHT_HIP     = 24
MP_LEFT_INDEX    = 19
MP_RIGHT_INDEX   = 20


def _lm(landmarks, idx):
    """Devuelve (x, y, visibility) de un landmark."""
    lm = landmarks[idx]
    return (lm.x, lm.y, lm.visibility)


def _mid(lm_a, lm_b):
    """Punto medio entre dos landmarks."""
    return ((lm_a[0] + lm_b[0]) / 2,
            (lm_a[1] + lm_b[1]) / 2,
            min(lm_a[2], lm_b[2]))


# ──────────────────────────────────────────────
# Clase principal
# ──────────────────────────────────────────────

class ErgonomicsService:
    """
    Servicio que captura frames de una o dos cámaras,
    detecta la pose con MediaPipe y calcula REBA + RULA.

    Uso básico:
        svc = ErgonomicsService()
        svc.start(camera_lateral=0, camera_frontal=1)
        data = svc.get_latest()
        svc.stop()
    """

    RISK_LEVELS = ["Insignificante", "Bajo", "Medio", "Alto", "Muy alto"]  # REBA
    RULA_LEVELS = ["Aceptable", "Investigar", "Cambiar pronto", "Cambiar ya"]

    def __init__(self, fps_target: int = 15):
        self.fps_target   = fps_target
        self._lock        = threading.Lock()
        self._running     = False
        self._thread_lat  = None
        self._thread_fro  = None

        # Último resultado calculado (compartido con WebSocket)
        self._latest: Dict[str, Any] = {}

        # ── Medición de tiempo por tarea ──
        self._task_active       = False
        self._task_id           = None
        self._task_start_time   = None
        # Acumuladores: {task_id: {nivel: segundos}}
        self._task_reba_time:   Dict[str, Dict[str, float]] = {}
        self._task_rula_time:   Dict[str, Dict[str, float]] = {}
        self._last_tick_time    = None

        # ── Filtros y detección de repeticiones ──
        self._filtro   = FiltroAngulos(alpha=0.3)
        self._detector = DetectorRepeticiones(ventana_s=10.0, fps=fps_target)
        self._frame_count = 0

        # ── MediaPipe ──
        self._pose_lat = None   # instancia para cámara lateral
        self._pose_fro = None   # instancia para cámara frontal

        # ── Última imagen anotada (para streaming MJPEG) ──
        self._frame_lateral  = None
        self._frame_frontal  = None
        
        # ── Calibración ──
        self._calibrating              = False
        self._calibrated               = False
        self._calibration_frames:      List[Dict[str, float]] = []
        self._reference_angles:        Dict[str, float] = {}
        self._calibration_participant: str = None
        self._calibration_dir          = "calibration_profiles"
        os.makedirs(self._calibration_dir, exist_ok=True)

    # ──────────────────────────────────────────
    # Arranque y parada
    # ──────────────────────────────────────────

    def _create_pose(self):
        """Crea una nueva instancia de MediaPipe Pose."""
        return mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def start(self, camera_lateral: int = 0, camera_frontal: Optional[int] = None):
        if self._running:
            logger.info("Reiniciando ErgonomicsService con nueva configuración.")
            self._running = False
            if self._thread_lat and self._thread_lat.is_alive():
                self._thread_lat.join(timeout=2)
            if self._thread_fro and self._thread_fro.is_alive():
                self._thread_fro.join(timeout=2)
            if self._pose_lat:
                self._pose_lat.close()
                self._pose_lat = None
            if self._pose_fro:
                self._pose_fro.close()
                self._pose_fro = None
            self._frame_lateral = None
            self._frame_frontal = None
            time.sleep(0.3)


        self._running = True

        try:
            self._pose_lat = self._create_pose()
            logger.info("✅ MediaPipe Pose (lateral) inicializado")
        except Exception as e:
            self._running = False
            logger.error(f"❌ Error inicializando MediaPipe: {e}", exc_info=True)
            raise RuntimeError(f"Error inicializando MediaPipe: {e}")

        # Probar que la cámara abre ANTES de lanzar el hilo
        test_cap = cv2.VideoCapture(camera_lateral)
        if not test_cap.isOpened():
            self._running = False
            raise RuntimeError(f"No se puede abrir la cámara {camera_lateral}")
        test_cap.release()
        logger.info(f"✅ Cámara {camera_lateral} verificada")

        self._thread_lat = threading.Thread(
            target=self._capture_loop,
            args=(camera_lateral, "lateral"),
            daemon=True,
            name="ergo-lateral"
        )
        self._thread_lat.start()
        logger.info(f"✅ Cámara lateral iniciada (índice {camera_lateral})")

        if camera_frontal is not None:
            try:
                self._pose_fro = self._create_pose()
            except Exception as e:
                logger.error(f"❌ Error inicializando MediaPipe frontal: {e}", exc_info=True)
                raise RuntimeError(f"Error inicializando MediaPipe frontal: {e}")

            test_cap2 = cv2.VideoCapture(camera_frontal)
            if not test_cap2.isOpened():
                raise RuntimeError(f"No se puede abrir la cámara frontal {camera_frontal}")
            test_cap2.release()

            self._thread_fro = threading.Thread(
                target=self._capture_loop,
                args=(camera_frontal, "frontal"),
                daemon=True,
                name="ergo-frontal"
            )
            self._thread_fro.start()
            logger.info(f"✅ Cámara frontal iniciada (índice {camera_frontal})")

    def stop(self):
        """Detiene la captura."""
        self._running = False
        if self._thread_lat and self._thread_lat.is_alive():
            self._thread_lat.join(timeout=3)
        if self._thread_fro and self._thread_fro.is_alive():
            self._thread_fro.join(timeout=3)
        self._thread_lat = None
        self._thread_fro = None
        try:
            if self._pose_lat:
                self._pose_lat.close()
                self._pose_lat = None
        except Exception as e:
            logger.debug(f"No se pudo cerrar pose lateral: {e}")
        try:
            if self._pose_fro:
                self._pose_fro.close()
                self._pose_fro = None
        except Exception as e:
            logger.debug(f"No se pudo cerrar pose frontal: {e}")
        logger.info("🛑 ErgonomicsService detenido.")

    # ──────────────────────────────────────────
    # Calibración
    # ──────────────────────────────────────────

    def start_calibration(self, participant_id: str = None, warmup_s: float = 5.0):
        """
        Inicia la calibración en dos fases:
        1. Calentamiento (warmup_s segundos) — no se captura nada
        2. Captura (5 segundos) — se promedian los ángulos

        participant_id: identificador del participante para guardar el perfil
        warmup_s: segundos de espera antes de empezar a capturar
        """
        with self._lock:
            self._calibrating              = False
            self._calibrated               = False
            self._calibration_frames       = []
            self._calibration_participant  = participant_id
            self._calibration_phase        = "warmup"   # "warmup" | "capturing" | "done"
            self._calibration_warmup_end   = time.time() + warmup_s
            self._calibration_capture_end  = time.time() + warmup_s + 5.0
            self._calibrating              = True

        logger.info(
            f"📐 Calibración iniciada para '{participant_id}' "
            f"— calentamiento {warmup_s}s + captura 5s"
        )

    def finish_calibration(self) -> Dict[str, Any]:
        """
        Para la captura y calcula los ángulos de referencia.
        Guarda el perfil vinculado al participant_id.
        """
        with self._lock:
            self._calibrating = False
            self._calibration_phase = "done"
            frames = list(self._calibration_frames)
            participant_id = self._calibration_participant

        if not frames:
            logger.warning("⚠️ Calibración sin frames — se usarán valores por defecto")
            return {"status": "empty", "reference_angles": {}, "frames_used": 0}

        # Descartar el primer 20% de frames (persona aún colocándose)
        n_discard = max(1, len(frames) // 5)
        frames_valid = frames[n_discard:]

        if not frames_valid:
            frames_valid = frames

        # Promediar ángulos usando todas las claves disponibles en la muestra,
        # no solo las del primer frame, para evitar que la calibración dependa
        # del orden de llegada de las vistas lateral/frontal.
        all_keys = sorted({k for f in frames_valid for k in f.keys()})
        reference = {}
        for k in all_keys:
            values = [f[k] for f in frames_valid if k in f]
            if values:
                # Usar mediana en lugar de media para mayor robustez
                sorted_vals = sorted(values)
                mid = len(sorted_vals) // 2
                reference[k] = round(float(sorted_vals[mid]), 1)

        with self._lock:
            self._reference_angles = reference
            self._calibrated       = True

        # Guardar perfil en disco
        self._save_calibration_profile(participant_id, reference, len(frames_valid))

        logger.info(
            f"✅ Calibración completada para '{participant_id}' "
            f"con {len(frames_valid)} frames válidos: {reference}"
        )
        return {
            "status":           "ok",
            "participant_id":   participant_id,
            "reference_angles": reference,
            "frames_used":      len(frames_valid),
            "frames_discarded": n_discard,
        }

    def load_calibration_profile(self, participant_id: str) -> bool:
        """
        Carga el perfil de calibración de un participante desde disco.
        Devuelve True si se encontró y cargó correctamente.
        """
        path = self._profile_path(participant_id)
        if not os.path.exists(path):
            logger.info(f"ℹ️ No hay perfil de calibración para '{participant_id}'")
            return False

        try:
            with open(path, "r", encoding="utf-8") as f:
                profile = json.load(f)
            reference = profile.get("reference_angles", {})
            if not reference:
                return False
            with self._lock:
                self._reference_angles        = reference
                self._calibrated              = True
                self._calibration_participant = participant_id
            logger.info(
                f"✅ Perfil de calibración cargado para '{participant_id}': {reference}"
            )
            return True
        except Exception as e:
            logger.error(f"❌ Error cargando perfil de calibración: {e}")
            return False

    def get_calibration_status(self) -> Dict[str, Any]:
        """Devuelve el estado actual de la calibración."""
        with self._lock:
            phase = getattr(self, "_calibration_phase", "idle")
            warmup_end   = getattr(self, "_calibration_warmup_end",  0)
            capture_end  = getattr(self, "_calibration_capture_end", 0)
            now = time.time()

            # Calcular progreso
            if phase == "warmup":
                remaining = max(0.0, warmup_end - now)
                progress  = 0.0
            elif phase == "capturing":
                capture_duration = 5.0
                elapsed  = capture_duration - max(0.0, capture_end - now)
                progress = min(1.0, elapsed / capture_duration)
                remaining = max(0.0, capture_end - now)
            else:
                progress  = 1.0 if self._calibrated else 0.0
                remaining = 0.0

            return {
                "calibrated":        self._calibrated,
                "calibrating":       self._calibrating,
                "phase":             phase,
                "progress":          round(progress, 2),
                "remaining_s":       round(remaining, 1),
                "frames_captured":   len(self._calibration_frames),
                "reference_angles":  dict(self._reference_angles),
                "participant_id":    self._calibration_participant,
            }

    def _save_calibration_profile(
        self, participant_id: str, reference: Dict[str, float], frames_used: int
    ):
        """Guarda el perfil de calibración en disco."""
        if not participant_id:
            return
        profile = {
            "participant_id":   participant_id,
            "reference_angles": reference,
            "frames_used":      frames_used,
            "timestamp":        time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        path = self._profile_path(participant_id)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2, ensure_ascii=False)
            logger.info(f"💾 Perfil de calibración guardado: {path}")
        except Exception as e:
            logger.error(f"❌ Error guardando perfil: {e}")

    def _profile_path(self, participant_id: str) -> str:
        """Ruta del archivo de perfil de calibración."""
        safe_id = (participant_id or "default").replace(" ", "_").replace("/", "_")
        return os.path.join(self._calibration_dir, f"calibration_{safe_id}.json")
    
    # ──────────────────────────────────────────
    # Control de tareas (llamado desde las rutas)
    # ──────────────────────────────────────────

    def start_task(self, task_id: str):
        """Empieza a medir el tiempo ergonómico para una tarea."""
        with self._lock:
            self._task_active     = True
            self._task_id         = task_id
            self._task_start_time = time.time()
            self._last_tick_time  = time.time()
            if task_id not in self._task_reba_time:
                self._task_reba_time[task_id] = {lvl: 0.0 for lvl in self.RISK_LEVELS}
            if task_id not in self._task_rula_time:
                self._task_rula_time[task_id] = {lvl: 0.0 for lvl in self.RULA_LEVELS}
        logger.info(f"⏱️  Ergonomía: tarea '{task_id}' iniciada")

    
    def stop_task(self) -> Dict[str, Any]:
        """
        Para la medición de la tarea actual.
        Devuelve el resumen de tiempos acumulados.
        """
        with self._lock:
            if not self._task_active:
                return {}
            task_id = self._task_id
            self._task_active = False
            duration = time.time() - (self._task_start_time or time.time())
            result = {
                "task_id":        task_id,
                "duration_s":     round(duration, 2),
                "reba_time_s":    dict(self._task_reba_time.get(task_id, {})),
                "rula_time_s":    dict(self._task_rula_time.get(task_id, {})),
            }
        logger.info(f"⏹️  Ergonomía: tarea '{task_id}' finalizada — {result}")
        return result

    def get_task_summary(self, task_id: str) -> Dict[str, Any]:
        """Devuelve el resumen acumulado de una tarea (sin pararla)."""
        with self._lock:
            return {
                "task_id":     task_id,
                "reba_time_s": dict(self._task_reba_time.get(task_id, {})),
                "rula_time_s": dict(self._task_rula_time.get(task_id, {})),
            }

    def get_all_task_summaries(self) -> Dict[str, Any]:
        """Devuelve todos los resúmenes acumulados."""
        with self._lock:
            return {
                tid: {
                    "reba_time_s": dict(self._task_reba_time.get(tid, {})),
                    "rula_time_s": dict(self._task_rula_time.get(tid, {})),
                }
                for tid in set(list(self._task_reba_time.keys()) + list(self._task_rula_time.keys()))
            }

    # ──────────────────────────────────────────
    # Acceso al último resultado
    # ──────────────────────────────────────────

    def get_latest(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._latest)

    def get_frame_lateral(self) -> Optional[bytes]:
        """Devuelve el último frame lateral anotado como JPEG."""
        with self._lock:
            return self._frame_lateral

    def get_frame_frontal(self) -> Optional[bytes]:
        """Devuelve el último frame frontal anotado como JPEG."""
        with self._lock:
            if self._frame_frontal is not None:
                return self._frame_frontal
        # Si no hay cámara frontal, devolver un frame negro con mensaje
            if self._frame_lateral is not None:
                return self._frame_lateral  # fallback a lateral
            return None

    # ──────────────────────────────────────────
    # Bucle de captura (se ejecuta en hilo propio)
    # ──────────────────────────────────────────

    def _capture_loop(self, camera_index: int, view: str):
        """Bucle principal de captura y análisis para una cámara."""
        cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        if not cap.isOpened():
            logger.error(f"❌ No se pudo abrir la cámara {camera_index} ({view})")
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, self.fps_target)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        # Calentamiento: descartar primeros frames hasta que la cámara esté lista
        for _ in range(10):
            cap.read()
            time.sleep(0.05)

        interval = 1.0 / self.fps_target
        pose_instance = self._pose_lat if view == "lateral" else self._pose_fro
        last_debug_log = 0.0
        last_warning_log = 0.0
        last_pose_reset = 0.0

        logger.info(f"📷 Bucle de captura '{view}' iniciado (cámara {camera_index})")

        try:
            while self._running:
                try:
                    t0 = time.time()
                    ret, frame = cap.read()
                    now = time.time()
                    if not ret:
                        if now - last_warning_log >= 1.0:
                            logger.warning(f"❌ Cámara {camera_index} ({view}): no frame")
                            last_warning_log = now
                        time.sleep(0.05)
                        continue
                    elif now - last_debug_log >= 1.0:
                        logger.debug(f"📷 Cámara {camera_index} ({view}): frame OK {frame.shape}")
                        last_debug_log = now

                    # Convertir BGR → RGB para MediaPipe
                    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    if frame_rgb.size == 0:
                        time.sleep(0.05)
                        continue

                    try:
                        results = pose_instance.process(frame_rgb)
                    except Exception as e:
                        msg = str(e)
                        if "timestamp mismatch" in msg or "CalculatorGraph::Run" in msg:
                            logger.warning(
                                f"⚠️ MediaPipe timestamp mismatch en {view}; reiniciando pipeline de pose..."
                            )
                            try:
                                if pose_instance is not None:
                                    pose_instance.close()
                            except Exception:
                                pass
                            if view == "lateral":
                                self._pose_lat = self._create_pose()
                                pose_instance = self._pose_lat
                            else:
                                self._pose_fro = self._create_pose()
                                pose_instance = self._pose_fro
                            last_pose_reset = time.time()
                            time.sleep(0.2)
                            continue
                        logger.debug(f"⚠️ Error procesando pose ({view}): {e}")
                        time.sleep(0.05)
                        continue

                    angles = {}
                    reba_result = {}
                    rula_result = {}

                    if results.pose_landmarks:
                        angles_raw = self._extract_angles(results.pose_landmarks.landmark, view)

                        # Acumular frames de calibración
                        if self._calibrating and angles_raw:
                            now = time.time()
                            warmup_end  = getattr(self, "_calibration_warmup_end",  0)
                            capture_end = getattr(self, "_calibration_capture_end", 0)

                            with self._lock:
                                if now < warmup_end:
                                    self._calibration_phase = "warmup"
                                elif now < capture_end:
                                    self._calibration_phase = "capturing"
                                    self._calibration_frames.append(dict(angles_raw))
                                else:
                                    if self._calibrating:
                                        self._calibrating = False
                                        self._calibration_phase = "done"
                                        logger.info(
                                            f"⏰ Captura de calibración finalizada automáticamente "
                                            f"({len(self._calibration_frames)} frames)"
                                        )

                        # Aplicar calibración (restar ángulos de referencia)
                        angles = self._apply_calibration(angles_raw)

                        reba_result = {}
                        rula_result = {}

                        # Solo calculamos REBA/RULA completos desde la cámara lateral
                        if view == "lateral":
                            reba_result = self._compute_reba(angles)
                            rula_result = calcular_rula(
                                angles.get("tronco", 0),
                                angles.get("cuello", 0),
                                angles.get("brazo",  0),
                                angles.get("antebrazo", 90),
                                angles.get("muneca",  0),
                            )
                            self._frame_count += 1
                            if angles:
                                self._detector.añadir_muestra(list(angles.values()))

                        # Anotar el frame
                        frame = self._draw_overlay(frame, results, angles, reba_result, rula_result, view)

                    # Codificar frame anotado como JPEG
                    _, jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    jpeg_bytes = jpeg.tobytes()

                    # Guardar resultado y actualizar contadores de tiempo
                    with self._lock:
                        if view == "lateral":
                            self._frame_lateral = jpeg_bytes
                            self._latest = {
                                "view":        view,
                                "angles":      angles,
                                "reba":        reba_result,
                                "rula":        rula_result,
                                "task_active": self._task_active,
                                "task_id":     self._task_id,
                                "timestamp":   time.time(),
                            }
                            self._tick_task_time(reba_result, rula_result)
                        else:
                            self._frame_frontal = jpeg_bytes
                            if "frontal" not in self._latest:
                                self._latest["frontal"] = {}
                            self._latest["frontal"] = {
                                "angles":  angles,
                                "reba":    reba_result,
                                "rula":    rula_result,
                            }

                    # Respetar el fps objetivo
                    elapsed = time.time() - t0
                    sleep_t = max(0.0, interval - elapsed)
                    time.sleep(sleep_t)

                except Exception as e:
                    # Un frame malo nunca debe matar el hilo.
                    logger.warning(
                        f"⚠️ Excepción procesando frame en '{view}': {type(e).__name__}: {e}"
                    )
                    time.sleep(0.05)
                    continue
        finally:
            try:
                cap.release()
            except Exception:
                pass
            logger.info(f"📷 Bucle de captura '{view}' detenido (cámara liberada).")
    
    # ──────────────────────────────────────────
    # Extracción de ángulos desde landmarks
    # ──────────────────────────────────────────

    def _extract_angles(self, landmarks, view: str) -> Dict[str, float]:
        """
        Extrae ángulos según la vista de la cámara.
        - Lateral: flexión tronco, cuello, brazo, codo, muñeca
        - Frontal:  inclinación lateral cuello, abducción brazos,
                    inclinación lateral tronco, desviación lateral muñeca
        """
        try:
            # Landmarks comunes
            oreja_d   = _lm(landmarks, MP_RIGHT_EAR)
            oreja_i   = _lm(landmarks, MP_LEFT_EAR)
            hombro_d  = _lm(landmarks, MP_RIGHT_SHOULDER)
            hombro_i  = _lm(landmarks, MP_LEFT_SHOULDER)
            codo_d    = _lm(landmarks, MP_RIGHT_ELBOW)
            codo_i    = _lm(landmarks, MP_LEFT_ELBOW)
            muneca_d  = _lm(landmarks, MP_RIGHT_WRIST)
            muneca_i  = _lm(landmarks, MP_LEFT_WRIST)
            cadera_d  = _lm(landmarks, MP_RIGHT_HIP)
            cadera_i  = _lm(landmarks, MP_LEFT_HIP)
            indice_d  = _lm(landmarks, MP_RIGHT_INDEX)
            indice_i  = _lm(landmarks, MP_LEFT_INDEX)

            hombro_c  = _mid(hombro_d, hombro_i)
            cadera_c  = _mid(cadera_d, cadera_i)
            oreja_c   = _mid(oreja_d, oreja_i)

            if view == "lateral":
                # ── Vista lateral: ángulos de flexión ──
                raw = {
                    "tronco":    angulo_tronco_vertical(hombro_c, cadera_c),
                    "cuello":    angulo_cuello(oreja_d, hombro_d, cadera_d),
                    "brazo":     angulo_brazo_tronco(hombro_d, codo_d, cadera_d),
                    "antebrazo": angulo_antebrazo(hombro_d, codo_d, muneca_d),
                    "muneca":    angulo_muneca(codo_d, muneca_d, indice_d),
                }
            else:
                # ── Vista frontal: ángulos laterales ──
                # Inclinación lateral del cuello:
                # ángulo entre la línea oreja-oreja y la línea hombro-hombro
                vec_orejas   = np.array([oreja_i[0] - oreja_d[0],
                                         oreja_i[1] - oreja_d[1]])
                vec_hombros  = np.array([hombro_i[0] - hombro_d[0],
                                         hombro_i[1] - hombro_d[1]])
                from angulos import _angulo_entre_vectores
                cuello_lateral = _angulo_entre_vectores(vec_orejas, vec_hombros)

                # Inclinación lateral del tronco:
                # ángulo entre línea hombro-hombro y línea cadera-cadera
                vec_caderas  = np.array([cadera_i[0] - cadera_d[0],
                                         cadera_i[1] - cadera_d[1]])
                tronco_lateral = _angulo_entre_vectores(vec_hombros, vec_caderas)

                # Abducción brazo derecho:
                # ángulo entre vector hombro→codo y vector vertical
                vec_brazo_d  = np.array([codo_d[0] - hombro_d[0],
                                         codo_d[1] - hombro_d[1]])
                vertical     = np.array([0.0, 1.0])
                abduccion_d  = _angulo_entre_vectores(vec_brazo_d, vertical)

                # Desviación lateral muñeca derecha:
                vec_antebr_d = np.array([muneca_d[0] - codo_d[0],
                                         muneca_d[1] - codo_d[1]])
                vec_mano_d   = np.array([indice_d[0] - muneca_d[0],
                                         indice_d[1] - muneca_d[1]])
                muneca_lat_d = _angulo_entre_vectores(vec_antebr_d, vec_mano_d)
                muneca_lat_d = abs(180.0 - muneca_lat_d)

                raw = {
                    "cuello_lateral":  cuello_lateral,
                    "tronco_lateral":  tronco_lateral,
                    "abduccion_brazo": abduccion_d,
                    "muneca_lateral":  muneca_lat_d,
                }

            filtered = self._filtro.filtrar_dict(raw)
            return {k: round(float(v), 1) for k, v in filtered.items()}

        except Exception as e:
            logger.debug(f"_extract_angles ({view}) error: {e}")
            return {}
    
    def _apply_calibration(self, angles: Dict[str, float]) -> Dict[str, float]:
        """
        Resta los ángulos de referencia (postura neutra) a los ángulos medidos.
        Si no se ha calibrado, devuelve los ángulos sin modificar.
        """
        if not self._calibrated or not self._reference_angles:
            return angles
        corrected = {}
        for k, v in angles.items():
            ref = self._reference_angles.get(k, 0.0)
            corrected[k] = round(float(v) - float(ref), 1)
        return corrected

    # ──────────────────────────────────────────
    # Cálculo de REBA
    # ──────────────────────────────────────────

    def _compute_reba(self, angles: Dict[str, float]) -> Dict[str, Any]:
        if not angles:
            return {}
        try:
            rep_info = self._detector.analizar(self._frame_count)
            return calcular_reba_completo(
                angulo_tronco        = angles.get("tronco",    0),
                angulo_cuello        = angles.get("cuello",    0),
                angulo_brazo         = angles.get("brazo",     0),
                angulo_antebrazo_val = angles.get("antebrazo", 90),
                angulo_muneca_val    = angles.get("muneca",    0),
                actividad_repetitiva = rep_info.get("es_repetitivo", False),
            )
        except Exception as e:
            logger.debug(f"_compute_reba error: {e}")
            return {}

    # ──────────────────────────────────────────
    # Acumulador de tiempo por nivel de riesgo
    # ──────────────────────────────────────────

    def _tick_task_time(self, reba: Dict, rula: Dict):
        """
        Llamado dentro del lock. Acumula el tiempo transcurrido
        desde el último tick en el nivel de riesgo actual.
        """
        if not self._task_active or not self._task_id:
            return

        now   = time.time()
        delta = now - (self._last_tick_time or now)
        self._last_tick_time = now

        nivel_reba = reba.get("nivel_riesgo")
        nivel_rula = rula.get("nivel_riesgo")
        tid        = self._task_id

        if nivel_reba and nivel_reba in self._task_reba_time.get(tid, {}):
            self._task_reba_time[tid][nivel_reba] += delta

        if nivel_rula and nivel_rula in self._task_rula_time.get(tid, {}):
            self._task_rula_time[tid][nivel_rula] += delta

    # ──────────────────────────────────────────
    # Anotación visual del frame
    # ──────────────────────────────────────────

    def _draw_overlay(self, frame, results, angles, reba, rula, view):
        """Dibuja el esqueleto y los scores sobre el frame."""
        mp_drawing = mp.solutions.drawing_utils
        mp_drawing.draw_landmarks(
            frame,
            results.pose_landmarks,
            mp.solutions.pose.POSE_CONNECTIONS,
            mp_drawing.DrawingSpec(color=(0, 255, 0), thickness=2, circle_radius=3),
            mp_drawing.DrawingSpec(color=(255, 255, 255), thickness=2),
        )

        # Score REBA
        score_reba  = reba.get("score_reba", "?")
        nivel_reba  = reba.get("nivel_riesgo", "?")
        color_reba  = reba.get("color_riesgo", (200, 200, 200))
        score_rula  = rula.get("score_rula", "?")
        nivel_rula  = rula.get("nivel_riesgo", "?")

        # Fondo semitransparente
        overlay = frame.copy()
        cv2.rectangle(overlay, (5, 5), (300, 110), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)

        cv2.putText(frame, f"REBA: {score_reba} ({nivel_reba})",
                    (10, 30),  cv2.FONT_HERSHEY_SIMPLEX, 0.6, color_reba, 2)
        cv2.putText(frame, f"RULA: {score_rula} ({nivel_rula})",
                    (10, 55),  cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 50), 2)
        cv2.putText(frame, f"Tronco:{angles.get('tronco','?')}  Cuello:{angles.get('cuello','?')}",
                    (10, 80),  cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
        cv2.putText(frame, f"Brazo:{angles.get('brazo','?')}  Antebr:{angles.get('antebrazo','?')}  Muneca:{angles.get('muneca','?')}",
                    (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (200, 200, 200), 1)
        cv2.putText(frame, f"[{view}]",
                    (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (150, 150, 255), 1)

        return frame
"""
Medir la ergonomía
- Gestión de 2 cámaras (lateral + frontal)
- Calcular ángulos articulares, MediaPipe Pose
- Puntuación con REBA y RULA 
- Mide tiempo acumulado en cada nivel de riesgo por tarea
"""