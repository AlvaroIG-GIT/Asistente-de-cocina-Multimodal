"""Voz de entrada: reconoce órdenes habladas con Vosk, sin internet.

Cómo se evita que el asistente se oiga a sí mismo (el micrófono capta su voz):
  1. Vocabulario cerrado por pantalla: solo se reconocen las frases que valen ahí.
  2. Mientras el asistente habla, SOLO se escucha «pausa» / «espera» (palabras que no
     aparecen en las recetas). Con auriculares (--auriculares) se escucha todo.
  3. Al terminar de hablar se ignora el micrófono un instante (la cola del eco).
  4. Se descartan los resultados poco seguros.

Órdenes (cada una se sigue pudiendo dar con gestos o con el teclado):
  Selección:  el nombre de una receta ("flan", "tarta de queso", "queso", "chocolate"...).
  Receta:     siguiente · anterior · repetir · pausa · seguir
  Fin:        siguiente (otra receta) · anterior (último paso) · salir
"""
import json
import queue
import threading
import time
from pathlib import Path

from asistente import FIN, LEYENDO, SELECCION

CONFIANZA_MIN = 0.6    # por debajo, el resultado se descarta
COLA_SILENCIO = 0.6    # segundos tras hablar el asistente en los que se ignora el micrófono

ORDENES = {
    "NEXT": ["siguiente", "siguiente paso", "adelante", "empezar"],
    "PREV": ["anterior", "paso anterior", "atrás"],
    "REPEAT": ["repetir", "otra vez"],
    "PAUSE": ["pausa", "pausar", "espera"],
    "RESUME": ["seguir", "sigue", "continúa"],
    "EXIT": ["salir", "cerrar"],
}


# ============================================================ vocabulario por pantalla
def _frases(*ordenes):
    return {frase: ("CMD", orden) for orden in ordenes for frase in ORDENES[orden]}


def vocabulario(estado, hablando, recetas, auriculares=False):
    """{frase: orden} que se escucha ahora. Vacío = no escuchar."""
    callado = auriculares or not hablando
    if estado == SELECCION:
        if not callado:
            return {}
        vocab = {}
        for receta in recetas.values():
            alias = receta.get("alias") or [receta["nombre"]]
            for a in alias:
                vocab[a.strip().lower()] = ("SELECT", receta["id"])
        return vocab
    if estado == LEYENDO:
        if not callado:
            return _frases("PAUSE")  # hablando: solo «pausa»
        return _frases("NEXT", "PREV", "REPEAT", "PAUSE", "RESUME")
    if estado == FIN:
        if not callado:
            return {}
        vocab = _frases("PREV", "EXIT")
        vocab.update({"siguiente": ("CMD", "NEXT"), "otra receta": ("CMD", "NEXT")})
        return vocab
    return {}


def elegir_frase(texto, vocab):
    """La frase del vocabulario que corresponde al texto reconocido, o None."""
    if texto in vocab:
        return texto
    palabras = f" {texto} "
    for frase in sorted(vocab, key=len, reverse=True):  # la más larga primero
        if f" {frase} " in palabras:
            return frase
    return None


def buscar_modelo(base=None):
    """Carpeta del modelo de Vosk: 'modelo_voz' o cualquier 'vosk-model*' junto a main.py."""
    base = Path(base) if base else Path(__file__).resolve().parent
    candidatos = [base / "modelo_voz"] + sorted(base.glob("vosk-model*"))
    for carpeta in candidatos:
        if not carpeta.is_dir():
            continue
        if (carpeta / "am").is_dir():
            return carpeta
        for sub in sorted(carpeta.iterdir()):  # a veces el zip trae una carpeta dentro de otra
            if sub.is_dir() and (sub / "am").is_dir():
                return sub
    return None


# ============================================================ escucha
class Escucha(threading.Thread):
    """Escucha el micrófono en un hilo aparte y deja las órdenes en una cola."""

    def __init__(self, ruta_modelo, recetas, contexto, auriculares=False,
                 dispositivo=None, cola_silencio=COLA_SILENCIO):
        super().__init__(daemon=True)
        self.ruta_modelo = ruta_modelo
        self.recetas = recetas
        self.contexto = contexto        # función -> (estado de la pantalla, ¿está hablando?)
        self.auriculares = auriculares
        self.dispositivo = dispositivo
        self.cola_silencio = cola_silencio
        self.error = None
        self.activa = False             # True cuando el micrófono ya está abierto
        self.oido = ("", 0.0)           # última frase entendida y cuándo
        self._cola = queue.Queue()
        self._parar = threading.Event()

    def pendientes(self):
        """Órdenes reconocidas desde la última vez: ('SELECT', id) o ('CMD', orden)."""
        while True:
            try:
                yield self._cola.get_nowait()
            except queue.Empty:
                return

    def detener(self):
        self._parar.set()

    def _emitir(self, resultado, vocab):
        texto = resultado.get("text", "").strip().lower()
        if not texto or texto == "[unk]":
            return
        confianzas = [p.get("conf", 1.0) for p in resultado.get("result", [])]
        if confianzas and min(confianzas) < CONFIANZA_MIN:
            return  # poco seguro: mejor no hacer nada que hacer lo que no era
        frase = elegir_frase(texto, vocab)
        if frase is None:
            return
        self.oido = (frase, time.monotonic())
        self._cola.put(vocab[frase])

    def run(self):
        try:
            import sounddevice as sd
            from vosk import KaldiRecognizer, Model, SetLogLevel

            SetLogLevel(-1)
            modelo = Model(str(self.ruta_modelo))
            audio = queue.Queue()

            def captar(indata, frames, tiempo, estado):
                audio.put(bytes(indata))

            reconocedores = {}
            actual = None
            hablaba, fin_habla = False, 0.0
            with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16",
                                   channels=1, device=self.dispositivo, callback=captar):
                self.activa = True
                while not self._parar.is_set():
                    try:
                        datos = audio.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    estado, hablando = self.contexto()
                    ahora = time.monotonic()
                    if hablando:
                        hablaba = True
                    elif hablaba:  # acaba de terminar de hablar
                        hablaba, fin_habla = False, ahora
                    vocab = vocabulario(estado, hablando, self.recetas, self.auriculares)
                    if (not self.auriculares and not hablando
                            and ahora - fin_habla < self.cola_silencio):
                        vocab = {}  # cola del eco
                    clave = tuple(sorted(vocab))
                    if not clave:
                        actual = None
                        continue
                    if clave != actual:
                        if clave not in reconocedores:
                            gramatica = json.dumps(list(clave) + ["[unk]"], ensure_ascii=False)
                            rec = KaldiRecognizer(modelo, 16000, gramatica)
                            rec.SetWords(True)
                            reconocedores[clave] = rec
                        reconocedores[clave].Reset()
                        actual = clave
                    rec = reconocedores[clave]
                    if rec.AcceptWaveform(datos):
                        self._emitir(json.loads(rec.Result()), vocab)
                    elif hablando and not self.auriculares:
                        # respuesta rápida a «pausa» sin esperar a que se calle quien habla
                        parcial = json.loads(rec.PartialResult()).get("partial", "").strip()
                        if parcial in vocab:
                            self._emitir({"text": parcial}, vocab)
                            rec.Reset()
        except Exception as e:  # cualquier fallo: la app sigue con gestos y teclado
            self.error = f"{type(e).__name__}: {e}"