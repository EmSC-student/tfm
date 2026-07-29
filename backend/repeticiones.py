import numpy as np
from collections import deque


class DetectorRepeticiones:
    """
    Analiza un buffer temporal de ángulos para detectar movimientos repetitivos
    mediante autocorrelación, tal como describe el artículo de referencia.

    La señal univariada se construye como la norma del vector de ángulos
    normalizados, reduciendo la dimensionalidad sin perder la dinámica.
    Un pico en la función de autocorrelación indica periodicidad.
    """

    def __init__(self, ventana_s=10.0, fps=30, umbral=0.35):
        """
        ventana_s : segundos de buffer a analizar (mínimo recomendado: 5s)
        fps       : frames por segundo de la cámara
        umbral    : distancia normalizada máxima para considerar repetición
                    (0=idéntico, 1=máxima diferencia; 0.35 es un buen valor)
        """
        self.fps = fps
        self.ventana_frames = int(ventana_s * fps)
        self.umbral = umbral
        self.buffer = deque(maxlen=self.ventana_frames)
        self.resultado = self._sin_repeticion()
        self._ultimo_frame = 0
        self._intervalo = max(10, int(fps * 0.5))  # Analizar cada ~0.5s

    def añadir_muestra(self, angulos: list):
        """Añade un frame de ángulos al buffer circular."""
        self.buffer.append(np.array(angulos, dtype=np.float32))

    def analizar(self, frame_actual: int = 0) -> dict:
        """
        Analiza el buffer y devuelve el resultado de repetitividad.
        Solo recalcula cada self._intervalo frames (eficiencia).
        """
        if frame_actual - self._ultimo_frame < self._intervalo and frame_actual > 0:
            return self.resultado
        self._ultimo_frame = frame_actual

        n = len(self.buffer)
        if n < self.fps * 3:          # Mínimo 3s de datos
            return self.resultado

        matriz = np.array(self.buffer)                 # (n, n_angulos)
        rangos = np.ptp(matriz, axis=0)
        rangos[rangos < 1.0] = 1.0
        matriz_norm = (matriz - matriz.min(axis=0)) / rangos
        señal = np.linalg.norm(matriz_norm, axis=1)   # Señal escalar

        self.resultado = self._autocorrelacion(señal)
        return self.resultado

    def _autocorrelacion(self, señal: np.ndarray) -> dict:
        n = len(señal)
        señal_c = señal - señal.mean()
        acf_full = np.correlate(señal_c, señal_c, mode='full')
        acf = acf_full[n - 1:]
        if acf[0] == 0:
            return self._sin_repeticion()
        acf = acf / acf[0]

        # Rango de periodos buscados: 0.5s–5s (12–120 rpm)
        lag_min = max(int(self.fps * 0.5), 5)
        lag_max = min(int(self.fps * 5.0), n // 2)
        if lag_min >= lag_max:
            return self._sin_repeticion()

        acf_rango = acf[lag_min:lag_max]
        idx_pico = np.argmax(acf_rango)
        valor_pico = float(acf_rango[idx_pico])
        periodo_frames = idx_pico + lag_min
        es_repetitivo = valor_pico > (1.0 - self.umbral)

        if es_repetitivo:
            rpm = (self.fps / periodo_frames) * 60.0
            mod = 1
        else:
            rpm = 0.0
            mod = 0

        return {
            "es_repetitivo":   es_repetitivo,
            "frecuencia_rpm":  rpm,
            "periodo_frames":  periodo_frames,
            "confianza":       valor_pico,
            "modificador_rula": mod,
            "modificador_reba": mod,
        }

    def _sin_repeticion(self) -> dict:
        return {"es_repetitivo": False, "frecuencia_rpm": 0.0,
                "periodo_frames": 0, "confianza": 0.0,
                "modificador_rula": 0, "modificador_reba": 0}

    def porcentaje_buffer(self) -> float:
        return (len(self.buffer) / self.ventana_frames) * 100.0


class FiltroAngulos:
    """
    Filtro de media móvil exponencial (EMA) para suavizar ángulos ruidosos.
    Especialmente útil en muñeca y mano, donde MediaPipe es menos preciso
    (señalado como limitación principal en el artículo de referencia).

    alpha cercano a 1.0 → responde rápido, más ruido
    alpha cercano a 0.0 → muy suavizado, más lento
    0.3 es un buen equilibrio para ergonomía en tiempo real
    """

    def __init__(self, alpha: float = 0.3):
        self.alpha = alpha
        self._valores: dict = {}

    def filtrar(self, nombre: str, valor: float) -> float:
        if nombre not in self._valores:
            self._valores[nombre] = valor
        else:
            self._valores[nombre] = (self.alpha * valor
                                     + (1.0 - self.alpha) * self._valores[nombre])
        return self._valores[nombre]

    def filtrar_dict(self, angulos: dict) -> dict:
        return {k: self.filtrar(k, v) for k, v in angulos.items()}


class GestorOclusiones:
    """
    Gestiona ángulos calculados a partir de landmarks con baja visibilidad.

    Si la visibilidad mínima de los landmarks usados cae bajo el umbral,
    se reutiliza el último valor válido en lugar del valor calculado
    (que podría ser erróneo por oclusión o keypoint incorrecto).

    Los ángulos interpolados se marcan con valido=False para mostrarlos
    en un color diferente en la visualización.
    """

    def __init__(self, umbral_visibilidad: float = 0.5, max_frames_stale: int = 15):
        self.umbral = umbral_visibilidad
        self.max_stale = max_frames_stale
        self._ultimos: dict = {}
        self._stale: dict = {}

    def validar_angulo(self, nombre: str, angulo: float,
                       visibilidades: list) -> tuple:
        """
        Retorna (angulo_final, es_valido).
        es_valido=False indica que se está usando el último valor conocido.
        """
        vis_min = min(visibilidades) if visibilidades else 0.0

        if vis_min >= self.umbral:
            self._ultimos[nombre] = angulo
            self._stale[nombre] = 0
            return angulo, True
        else:
            stale = self._stale.get(nombre, self.max_stale + 1)
            if stale <= self.max_stale and nombre in self._ultimos:
                self._stale[nombre] = stale + 1
                return self._ultimos[nombre], False
            else:
                self._stale[nombre] = self.max_stale + 1
                return angulo, False

"""
Detección de movimientos repetitivos por autocorrelación.
Clases:
  DetectorRepeticiones  — Autocorrelación para detectar movimientos cíclicos
  FiltroAngulos         — Filtro EMA para suavizar ángulos ruidosos
  GestorOclusiones      — Gestión de landmarks con baja visibilidad
"""