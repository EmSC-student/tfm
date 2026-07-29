import numpy as np

# UTILIDADES BASE
def _v2(punto):
    """Extrae solo x, y de un punto (descarta z si existe)."""
    return np.array(punto[:2], dtype=np.float64)


def _angulo_entre_vectores(v1, v2):
    #Ángulo entre dos vectores 2D en grados [0, 180].
    n1 = np.linalg.norm(v1)
    n2 = np.linalg.norm(v2)
    if n1 < 1e-6 or n2 < 1e-6:
        return 0.0
    cos_a = np.dot(v1, v2) / (n1 * n2)
    return np.degrees(np.arccos(np.clip(cos_a, -1.0, 1.0)))


# ÁNGULOS PRINCIPALES

def angulo_tronco_vertical(hombro, cadera):
    """
    Inclinación del tronco respecto a la vertical.

    Vista lateral: mide cuánto se inclina el torso hacia delante/atrás.
    Segmento: cadera → hombro (de abajo a arriba).
    Referencia: vector vertical hacia arriba (0, -1) en coordenadas imagen.

    Devuelve:
      0°       → tronco perfectamente erguido
      > 0°     → inclinación (hacia delante en vista lateral)
      Rango relevante REBA: 0–90°+
    """
    p_h = _v2(hombro)
    p_c = _v2(cadera)

    vec_tronco = p_h - p_c           # Cadera → Hombro (apunta "hacia arriba" en imagen)
    vertical_arriba = np.array([0.0, -1.0])  # Y decrece hacia arriba en imagen

    return _angulo_entre_vectores(vec_tronco, vertical_arriba)


def angulo_cuello(oreja, hombro, cadera):
    """
    Flexión del cuello respecto al eje del tronco.

    Vista lateral: mide cuánto adelanta la cabeza respecto al torso.
    Compara el vector hombro→oreja con el vector cadera→hombro (eje tronco).

    Devuelve:
      0°   → cabeza perfectamente alineada con el tronco
      > 0° → flexión cervical (cabeza adelantada/inclinada)
      Rango relevante REBA: 0–40°+
    """
    p_o = _v2(oreja)
    p_h = _v2(hombro)
    p_c = _v2(cadera)

    vec_cuello = p_o - p_h    # Hombro → Oreja (dirección del cuello/cabeza)
    vec_tronco = p_h - p_c    # Cadera → Hombro (eje del tronco, referencia)

    angulo_raw = _angulo_entre_vectores(vec_cuello, vec_tronco)

    # Cuando cuello y tronco están alineados, el ángulo entre los vectores
    # antiparalelos es ~180°. La desviación respecto a la alineación perfecta:
    return abs(180.0 - angulo_raw)


def angulo_brazo_tronco(hombro, codo, cadera):
    """
    Elevación del brazo (húmero) respecto al eje del tronco.

    Vista lateral: mide la flexión/extensión del hombro.
    Compara el vector hombro→codo con el eje del tronco (cadera→hombro).

    Devuelve:
      0°   → brazo colgando paralelo al tronco
      90°  → brazo horizontal hacia delante
      > 90° → brazo elevado por encima horizontal
      Rango relevante REBA: 0–180°
    """
    p_h = _v2(hombro)
    p_c_odo = _v2(codo)
    p_cad = _v2(cadera)

    vec_brazo   = p_c_odo - p_h   # Hombro → Codo
    vec_tronco  = p_cad - p_h     # Hombro → Cadera (hacia abajo, eje de referencia)

    return _angulo_entre_vectores(vec_brazo, vec_tronco)


def angulo_antebrazo(hombro, codo, muneca):
    """
    Flexión del codo (ángulo del antebrazo respecto al brazo).

    Ángulo articular clásico en el punto del codo.
    REBA evalúa si está en rango neutro (60–100°) o fuera.

    Devuelve: ángulo en grados [0, 180]
      180° → brazo completamente extendido
      90°  → codo en ángulo recto
      < 60° o > 100° → fuera del rango neutro REBA
    """
    return calcular_angulo_3puntos(hombro, codo, muneca)


def angulo_muneca(codo, muneca, indice):
    """
    Desviación de la muñeca respecto al eje del antebrazo.

    Ángulo articular en la muñeca entre antebrazo (codo→muñeca)
    y mano (muñeca→índice).
    REBA: neutro ≤ 15°, desviación > 15°.

    Devuelve: ángulo de desviación [0°, 90°]
      0°  → muñeca recta (alineada con antebrazo)
      > 15° → desviación que penaliza en REBA
    """
    angulo_articular = calcular_angulo_3puntos(codo, muneca, indice)
    # Cuando la muñeca está recta, el ángulo articular es ~180°
    # La desviación real es la diferencia con 180°
    return abs(180.0 - angulo_articular)


# ==============================================================================
# UTILIDAD GENÉRICA
# ==============================================================================

def calcular_angulo_3puntos(a, b, c):
    """
    Ángulo en el punto B formado por los segmentos B→A y B→C.
    Clásico ángulo articular. Devuelve [0, 180]°.
    Compatible con el código original.
    """
    pa = _v2(a)
    pb = _v2(b)
    pc = _v2(c)
    return _angulo_entre_vectores(pa - pb, pc - pb)


# Alias para compatibilidad hacia atrás
def calcular_angulo(a, b, c):
    return calcular_angulo_3puntos(a, b, c)

"""
Calculo de articulaciones:
  - Tronco (inclinación respecto a vertical)
  - Cuello (flexión respecto al tronco)
  - Brazo superior (elevación respecto al tronco)
  - Antebrazo (flexión en el codo)
  - Muñeca (desviación respecto al antebrazo)

Todos los ángulos usan coordenadas normalizadas de MediaPipe (x, y ∈ [0,1]).
En coordenadas imagen: X crece hacia la derecha, Y crece hacia ABAJO.
Por eso la "vertical hacia arriba" es el vector (0, -1).
"""