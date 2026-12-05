"""Gestos de la mano: cámara (MediaPipe), clasificación y reglas contra gestos accidentales.

Reutiliza las ideas de la calculadora: dedos extendidos medidos por distancias, voto
sobre varios fotogramas, tiempo de permanencia y disparo único.

Cómo se interpretan las manos:
  - Una mano  -> una postura (INDICE, DOS, PULGAR, PALMA).
  - Dos manos -> un número: la suma de los dedos extendidos de ambas.
El significado de cada postura depende de la pantalla:
  - Selección de receta: un dedo apunta (cursor); dos manos eligen por número.
  - Leyendo / fin: un dedo = siguiente, dos dedos = anterior, pulgar = repetir,
    palma abierta = pausa.
  - Al terminar la receta (fin) solo valen: 1 dedo = otra receta, 2 dedos = último paso
    y palma abierta mantenida 1,5 s = SALIR del programa.
"""
import math
import threading
import time
from collections import Counter, deque, namedtuple
from dataclasses import dataclass, field

from asistente import FIN, SELECCION

# ---- gestos y tiempos ----
COMANDOS = {"INDICE": "NEXT", "DOS": "PREV", "PULGAR": "REPEAT", "PALMA": "PAUSE"}
NOMBRES = {"NEXT": "Siguiente", "PREV": "Anterior", "REPEAT": "Repetir", "PAUSE": "Pausa",
           "EXIT": "Salir"}
ESPERA = {"NEXT": 0.8, "PREV": 0.8, "REPEAT": 0.8, "PAUSE": 0.5,  # pausa: orden urgente
          "EXIT": 1.5}                                           # salir: cierra el programa
ESPERA_NUMERO = 1.0
MARGEN_PUNTERO = (0.15, 0.12)  # parte de la imagen de la cámara que no se usa (bordes)
SUAVIZADO_PUNTERO = 0.35       # 0..1: más alto = el cursor sigue antes al dedo, pero tiembla más


# ============================================================ dedos y posturas
def _dist(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def dedos_extendidos(lm):
    """(pulgar, índice, corazón, anular, meñique); 1 = extendido.

    Se comparan distancias y no coordenadas 'y', para que funcione con la mano
    inclinada y sea igual para la mano izquierda y la derecha.
    """
    muneca = lm[0]
    pulgar = int(_dist(lm[4], lm[17]) > _dist(lm[3], lm[17]))
    otros = tuple(int(_dist(lm[t], muneca) > _dist(lm[t - 2], muneca)) for t in (8, 12, 16, 20))
    return (pulgar,) + otros


def postura(dedos):
    """Postura de UNA mano, o None. El pulgar solo importa en PULGAR: es el dedo
    que peor se detecta, así que la palma se reconoce con los otros cuatro."""
    p, i, c, a, m = dedos
    if i and c and a and m:
        return "PALMA"
    if i and c and not a and not m:
        return "DOS"
    if i and not c and not a and not m:
        return "INDICE"
    if p and not (i or c or a or m):
        return "PULGAR"
    return None


def etiqueta_de(dedos_manos):
    """Etiqueta (independiente de la pantalla) de lo que hacen las manos visibles."""
    if len(dedos_manos) == 1:
        return postura(dedos_manos[0])
    if len(dedos_manos) == 2:
        return f"NUM{sum(sum(m) for m in dedos_manos)}"
    return None


class Smoother:
    """Voto mayoritario sobre los últimos N fotogramas (quita el parpadeo)."""

    def __init__(self, size=7, min_votes=5):
        self.buffer = deque(maxlen=size)
        self.min_votes = min_votes

    def update(self, etiqueta):
        self.buffer.append(etiqueta)
        mejor, votos = Counter(self.buffer).most_common(1)[0]
        return mejor if votos >= self.min_votes else None


def a_pantalla(punta, tam, margen=MARGEN_PUNTERO):
    """Punta del índice (0..1 en la imagen de la cámara) -> píxeles de la ventana.
    Solo se usa la zona central de la imagen, para llegar a los bordes sin estirar el brazo."""
    nx = (punta[0] - margen[0]) / (1 - 2 * margen[0])
    ny = (punta[1] - margen[1]) / (1 - 2 * margen[1])
    nx, ny = min(max(nx, 0.0), 1.0), min(max(ny, 0.0), 1.0)
    return nx * (tam[0] - 1), ny * (tam[1] - 1)


# ============================================================ cámara
@dataclass
class Resultado:
    etiqueta: str = None   # gesto estable (ya votado), o None
    punta: tuple = None    # punta del índice (x, y) si hay UNA mano
    n_manos: int = 0
    imagen: bytes = b""    # miniatura RGB con los puntos de la mano dibujados
    tam: tuple = (0, 0)


class Camara(threading.Thread):
    """Lee la cámara y MediaPipe en un hilo aparte, para que la ventana vaya fluida."""

    def __init__(self, indice=0):
        super().__init__(daemon=True)
        self.indice = indice
        self.error = None      # texto del fallo, si lo hay
        self.activa = False    # True cuando ya llegan fotogramas
        self._resultado = Resultado()
        self._lock = threading.Lock()
        self._parar = threading.Event()

    def ultimo(self):
        with self._lock:
            return self._resultado

    def detener(self):
        self._parar.set()

    def run(self):
        cap = hands = None
        try:
            import cv2
            import mediapipe as mp

            cap = cv2.VideoCapture(self.indice)
            if not cap.isOpened():
                raise RuntimeError(f"no se pudo abrir la cámara {self.indice}")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            mp_manos = mp.solutions.hands
            dibujo = mp.solutions.drawing_utils
            hands = mp_manos.Hands(max_num_hands=2, model_complexity=0,
                                   min_detection_confidence=0.7,
                                   min_tracking_confidence=0.6)
            voto = Smoother()
            fallos = 0
            while not self._parar.is_set():
                ok, frame = cap.read()
                if not ok:
                    fallos += 1
                    if fallos > 100:
                        raise RuntimeError("la cámara dejó de enviar imagen")
                    time.sleep(0.01)
                    continue
                fallos = 0
                frame = cv2.flip(frame, 1)  # espejo: más natural para el usuario
                res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

                dedos, punta = [], None
                if res.multi_hand_landmarks:
                    for mano in res.multi_hand_landmarks:
                        dibujo.draw_landmarks(frame, mano, mp_manos.HAND_CONNECTIONS)
                        dedos.append(dedos_extendidos(mano.landmark))
                    if len(dedos) == 1:
                        p = res.multi_hand_landmarks[0].landmark[8]
                        punta = (p.x, p.y)
                etiqueta = voto.update(etiqueta_de(dedos))

                alto, ancho = frame.shape[:2]
                mini = cv2.resize(frame, (320, max(1, round(alto * 320 / ancho))))
                mini_rgb = cv2.cvtColor(mini, cv2.COLOR_BGR2RGB)
                with self._lock:
                    self._resultado = Resultado(etiqueta, punta, len(dedos),
                                                mini_rgb.tobytes(),
                                                (mini_rgb.shape[1], mini_rgb.shape[0]))
                    self.activa = True
        except Exception as e:  # cualquier fallo: la app sigue con teclado y ratón
            self.error = f"{type(e).__name__}: {e}"
        finally:
            if hands is not None:
                hands.close()
            if cap is not None:
                cap.release()


# ============================================================ reglas anti-gestos accidentales
Salida = namedtuple("Salida", "cursor texto progreso accion")
"""cursor: (x, y) en píxeles o None · texto: gesto que se está haciendo ·
progreso: 0..1 de la permanencia · accion: None, ("SELECT", índice) o ("CMD", comando)."""


class ControlGestos:
    """Traduce el gesto estable en cursor o en órdenes, según la pantalla.

    Tres capas contra los gestos accidentales:
      1. voto sobre varios fotogramas (en Camara),
      2. tiempo de permanencia antes de confirmar,
      3. disparo único: no se repite hasta soltar el gesto o cambiar a otro.
    Además, tras cambiar de pantalla el gesto que se mantiene deja de contar hasta
    que se suelta (así el dedo con el que eliges receta no pasa el primer paso).
    """

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.actual = None       # (tipo, valor) que se está manteniendo
        self.desde = 0.0
        self.disparado = False
        self.bloqueada = None    # etiqueta que no cuenta hasta que cambie
        self._ultima = None
        self._suave = None       # posición suavizada del cursor

    def rearmar(self):
        """Llamar cuando cambia la pantalla: bloquea el gesto que se está haciendo."""
        self.bloqueada = self._ultima

    def actualizar(self, res, estado, n_recetas, tam_pantalla, ahora):
        etiqueta = res.etiqueta if res else None
        self._ultima = etiqueta
        if self.bloqueada is not None:
            if etiqueta == self.bloqueada:
                etiqueta_valida = None
            else:
                self.bloqueada = None
                etiqueta_valida = etiqueta
        else:
            etiqueta_valida = etiqueta

        cursor, clave, texto = None, None, ""
        if estado == SELECCION:
            if etiqueta == "INDICE" and res.punta is not None:
                cursor = self._mover_cursor(res.punta, tam_pantalla)
            if etiqueta_valida and etiqueta_valida.startswith("NUM"):
                n = int(etiqueta_valida[3:])
                if 1 <= n <= n_recetas:
                    clave, texto = ("SELECT", n - 1), f"Receta {n}"
        else:
            cmd = COMANDOS.get(etiqueta_valida)
            if estado == FIN:
                # FIN: solo siguiente, anterior y salir. Repetir y pausa no sirven aquí
                # y se ignoran del todo (ni siquiera muestran barra de progreso).
                cmd = {"NEXT": "NEXT", "PREV": "PREV", "PAUSE": "EXIT"}.get(cmd)
            if cmd:
                clave, texto = ("CMD", cmd), NOMBRES[cmd]
        if cursor is None:
            self._suave = None

        if clave != self.actual:
            self.actual, self.desde, self.disparado = clave, ahora, False
        if clave is None:
            return Salida(cursor, "", 0.0, None)
        espera = ESPERA_NUMERO if clave[0] == "SELECT" else ESPERA[clave[1]]
        progreso = min((ahora - self.desde) / espera, 1.0)
        if self.disparado:
            return Salida(cursor, texto, 1.0, None)
        if progreso >= 1.0:
            self.disparado = True
            return Salida(cursor, texto, 1.0, clave)
        return Salida(cursor, texto, progreso, None)

    def _mover_cursor(self, punta, tam):
        x, y = a_pantalla(punta, tam)
        if self._suave is None:
            self._suave = (x, y)
        else:
            a = SUAVIZADO_PUNTERO
            self._suave = (self._suave[0] + a * (x - self._suave[0]),
                           self._suave[1] + a * (y - self._suave[1]))
        return round(self._suave[0]), round(self._suave[1])
