# ==============================================================================
# GRUPO A — Tronco y Cuello (piernas fijadas a 1)
# ==============================================================================
"""
La puntuación de piernas se fija a 1 (postura sentado/de pie
estable, sin información de piernas). Esto es conservador y correcto cuando
la cámara no captura las extremidades inferiores.
"""
def puntuacion_tronco(angulo, torsion=False, inclinacion_lateral=False):
    """
    Puntuación del tronco (1–5) según ángulo de flexión respecto a la vertical.

    Vista lateral:
      < 5°  → erguido          → 1
      5–20° → ligera flexión   → 2
      20–60°→ flexión moderada → 3
      > 60° → flexión severa   → 4
    Extensión (ángulo negativo > 5°) → mínimo 2.
    Modificadores: +1 si torsión O inclinación lateral.
    """
    ang = abs(angulo)

    if ang < 5:
        score = 1
    elif ang < 20:
        score = 2
    elif ang < 60:
        score = 3
    else:
        score = 4

    if angulo < -5:        # Extensión posterior
        score = max(score, 2)
    if torsion or inclinacion_lateral:
        score += 1

    return score


def puntuacion_cuello(angulo, torsion=False, inclinacion_lateral=False):
    """
    Puntuación del cuello (1–3) según ángulo de flexión respecto al tronco.

    Vista lateral:
      0–20° → posición aceptable  → 1
      > 20° → flexión excesiva    → 2
    Extensión → 2 siempre.
    Modificadores: +1 si torsión O inclinación lateral.
    """
    if angulo < 0:         # Extensión cervical
        score = 2
    elif angulo <= 20:
        score = 1
    else:
        score = 2

    if torsion or inclinacion_lateral:
        score += 1

    return score


# ==============================================================================
# GRUPO B — Brazo, Antebrazo, Muñeca
# ==============================================================================

def puntuacion_brazo(angulo, abduccion=False, hombro_elevado=False, apoyo=False):
    """
    Puntuación del brazo superior (1–6) según elevación respecto al tronco.

    Vista lateral (flexión/extensión del hombro):
      < 20°  → brazo pegado al cuerpo → 1
      20–45° → elevación ligera        → 2
      45–90° → elevación moderada      → 3
      > 90°  → elevación alta          → 4
    Extensión > 20° → mínimo 2.
    Modificadores: abducción/hombro elevado +1, apoyo -1 (mín 1).
    """
    ang = abs(angulo)

    if ang < 20:
        score = 1
    elif ang < 45:
        score = 2
    elif ang < 90:
        score = 3
    else:
        score = 4

    if angulo < -20:       # Extensión posterior del hombro
        score = max(score, 2)
    if abduccion or hombro_elevado:
        score += 1
    if apoyo:
        score -= 1

    return max(1, score)


def puntuacion_antebrazo(angulo):
    """
    Puntuación del antebrazo (1–2) según ángulo en el codo.

    Ángulo articular hombro–codo–muñeca:
      60–100° → rango neutro → 1
      fuera   → penaliza     → 2
    """
    if 60 <= abs(angulo) <= 100:
        return 1
    return 2


def puntuacion_muneca(angulo, torsion=False):
    """
    Puntuación de la muñeca (1–3) según desviación respecto al antebrazo.

    Desviación:
      0–15° → neutro   → 1
      > 15° → desviada → 2
    Modificador: +1 si hay torsión/pronación forzada.
    """
    score = 1 if abs(angulo) <= 15 else 2
    if torsion:
        score += 1
    return score


# ==============================================================================
# TABLAS REBA OFICIALES
# ==============================================================================

# Tabla A: tronco(1-5) × cuello(1-3) × piernas(1-4)
# Como no medimos piernas, fijamos piernas=1 (columna 0 de cada subtabla)
TABLA_A = [
    [[1, 2, 3, 4], [2, 3, 4, 5], [2, 4, 5, 6]],   # tronco=1
    [[2, 3, 4, 5], [3, 4, 5, 6], [4, 5, 6, 7]],   # tronco=2
    [[2, 4, 5, 6], [4, 5, 6, 7], [5, 6, 7, 8]],   # tronco=3
    [[3, 5, 6, 7], [5, 6, 7, 8], [6, 7, 8, 9]],   # tronco=4
    [[4, 6, 7, 8], [6, 7, 8, 9], [7, 8, 9, 9]],   # tronco=5
]

# Tabla B: brazo(1-6) × antebrazo(1-2) × muñeca(1-3)
TABLA_B = [
    [[1, 2, 2], [1, 2, 3]],   # brazo=1
    [[1, 2, 3], [2, 3, 4]],   # brazo=2
    [[3, 4, 5], [4, 5, 5]],   # brazo=3
    [[4, 5, 5], [5, 6, 7]],   # brazo=4
    [[6, 7, 8], [7, 8, 8]],   # brazo=5
    [[7, 8, 8], [8, 9, 9]],   # brazo=6
]

# Tabla C: scoreA(1-12) × scoreB(1-12)
TABLA_C = [
    [ 1,  1,  1,  2,  3,  3,  4,  5,  6,  7,  7,  7],
    [ 1,  2,  2,  3,  4,  4,  5,  6,  6,  7,  7,  8],
    [ 2,  3,  3,  3,  4,  5,  6,  7,  7,  8,  8,  8],
    [ 3,  4,  4,  4,  5,  6,  7,  8,  8,  9,  9,  9],
    [ 4,  4,  4,  5,  6,  7,  8,  8,  9,  9, 10, 10],
    [ 6,  6,  6,  7,  8,  8,  9,  9, 10, 10, 11, 11],
    [ 7,  7,  7,  8,  9,  9,  9, 10, 11, 11, 11, 12],
    [ 8,  8,  8,  9, 10, 10, 10, 11, 11, 12, 12, 12],
    [ 9,  9,  9,  9, 10, 10, 11, 11, 12, 12, 12, 12],
    [10, 10, 10, 10, 11, 11, 11, 12, 12, 12, 12, 12],
    [11, 11, 11, 11, 12, 12, 12, 12, 12, 12, 12, 12],
    [12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12, 12],
]


def _lookup_A(tronco, cuello, piernas=1):
    t = max(1, min(int(tronco), 5)) - 1
    c = max(1, min(int(cuello), 3)) - 1
    p = max(1, min(int(piernas), 4)) - 1
    return TABLA_A[t][c][p]


def _lookup_B(brazo, antebrazo, muneca):
    b  = max(1, min(int(brazo), 6)) - 1
    an = max(1, min(int(antebrazo), 2)) - 1
    mu = max(1, min(int(muneca), 3)) - 1
    return TABLA_B[b][an][mu]


def _lookup_C(score_a, score_b):
    a = max(1, min(int(score_a), 12)) - 1
    b = max(1, min(int(score_b), 12)) - 1
    return TABLA_C[a][b]


# ==============================================================================
# FUNCIÓN PRINCIPAL
# ==============================================================================

def calcular_reba_completo(
    angulo_tronco,
    angulo_cuello,
    angulo_brazo,
    angulo_antebrazo_val,
    angulo_muneca_val,
    # Parámetro mantenido por compatibilidad pero no usado (sin info de piernas)
    angulo_rodilla=0,
    # Modificadores posturales
    torsion_tronco=False,
    inclinacion_lateral_tronco=False,
    torsion_cuello=False,
    inclinacion_lateral_cuello=False,
    abduccion_brazo=False,
    hombro_elevado=False,
    apoyo_brazo=False,
    torsion_muneca=False,
    # Carga y agarre
    carga_kg=0,
    tipo_agarre="bueno",
    # Actividad (puede ser automático desde detector de repeticiones)
    actividad_repetitiva=False,
    postura_estatica=False,
    cambios_rapidos=False,
):
    """
    Calcula el score REBA completo para el tren superior.

    Las piernas se fijan internamente a puntuación 1 (postura de pie estable
    o sentado) ya que la cámara no cubre las extremidades inferiores.

    Parámetros de ángulos (grados, vista lateral):
      angulo_tronco        → flexión tronco vs vertical (0=erguido)
      angulo_cuello        → flexión cuello vs tronco (0=neutro)
      angulo_brazo         → elevación brazo vs tronco (0=colgando)
      angulo_antebrazo_val → ángulo codo hombro-codo-muñeca
      angulo_muneca_val    → desviación muñeca vs antebrazo

    Retorna dict con todos los scores intermedios, nivel de riesgo y color.
    """

    # --- GRUPO A ---
    s_tronco  = puntuacion_tronco(angulo_tronco, torsion_tronco, inclinacion_lateral_tronco)
    s_cuello  = puntuacion_cuello(angulo_cuello, torsion_cuello, inclinacion_lateral_cuello)
    s_piernas = 1  # Fijo: sin datos de piernas → asumimos postura estable

    score_A_tabla = _lookup_A(s_tronco, s_cuello, s_piernas)

    # Modificador de carga
    if carga_kg < 5:
        mod_carga = 0
    elif carga_kg < 10:
        mod_carga = 1
    else:
        mod_carga = 2

    score_A = score_A_tabla + mod_carga

    # --- GRUPO B ---
    s_brazo      = puntuacion_brazo(angulo_brazo, abduccion_brazo, hombro_elevado, apoyo_brazo)
    s_antebrazo  = puntuacion_antebrazo(angulo_antebrazo_val)
    s_muneca     = puntuacion_muneca(angulo_muneca_val, torsion_muneca)

    score_B_tabla = _lookup_B(s_brazo, s_antebrazo, s_muneca)

    agarre_map = {"bueno": 0, "regular": 1, "malo": 2, "inaceptable": 3}
    mod_agarre = agarre_map.get(tipo_agarre, 0)

    score_B = score_B_tabla + mod_agarre

    # --- TABLA C ---
    score_C = _lookup_C(score_A, score_B)

    # Modificador de actividad (puede venir del detector de repeticiones)
    mod_actividad = 0
    if actividad_repetitiva:
        mod_actividad += 1
    if postura_estatica:
        mod_actividad += 1
    if cambios_rapidos:
        mod_actividad += 1

    score_reba = max(1, min(score_C + mod_actividad, 15))

    # Nivel de riesgo y color para la UI
    if score_reba == 1:
        nivel, accion = "Insignificante", "Sin acción necesaria"
        color = (0, 220, 0)
    elif score_reba <= 3:
        nivel, accion = "Bajo", "Puede ser necesaria acción"
        color = (0, 200, 100)
    elif score_reba <= 7:
        nivel, accion = "Medio", "Acción necesaria"
        color = (0, 200, 255)
    elif score_reba <= 10:
        nivel, accion = "Alto", "Acción necesaria pronto"
        color = (0, 100, 255)
    else:
        nivel, accion = "Muy alto", "Acción inmediata"
        color = (0, 0, 255)

    return {
        "s_tronco":     s_tronco,
        "s_cuello":     s_cuello,
        "s_piernas":    s_piernas,
        "s_brazo":      s_brazo,
        "s_antebrazo":  s_antebrazo,
        "s_muneca":     s_muneca,
        "score_A_tabla": score_A_tabla,
        "score_B_tabla": score_B_tabla,
        "mod_carga":    mod_carga,
        "mod_agarre":   mod_agarre,
        "mod_actividad": mod_actividad,
        "score_A":      score_A,
        "score_B":      score_B,
        "score_C":      score_C,
        "score_reba":   score_reba,
        "nivel_riesgo": nivel,
        "accion":       accion,
        "color_riesgo": color,
    }


# Compatibilidad con código anterior
def reba_total(score_A, score_B):
    score_C = _lookup_C(score_A, score_B)
    if score_C <= 1:   riesgo = "Insignificante"
    elif score_C <= 3: riesgo = "Bajo"
    elif score_C <= 7: riesgo = "Medio"
    elif score_C <= 10: riesgo = "Alto"
    else:              riesgo = "Muy alto"
    return score_C, riesgo
