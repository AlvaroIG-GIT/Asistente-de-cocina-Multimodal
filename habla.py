"""Síntesis de voz (TTS). Cada lectura es un proceso aparte.
Pausar = matar el proceso; seguir = arrancar otro desde la última palabra."""
import subprocess
import sys
import threading

_CODIGO = r"""
import sys
import pyttsx3

rate = int(sys.argv[1])
texto = sys.stdin.buffer.read().decode("utf-8")
motor = pyttsx3.init()
motor.setProperty("rate", rate)
for v in motor.getProperty("voices"):
    if "spanish" in v.name.lower() or "español" in v.name.lower():
        motor.setProperty("voice", v.id)
        break


def al_empezar_palabra(name, location, length):
    print(location, flush=True)


motor.connect("started-word", al_empezar_palabra)
motor.say(texto)
motor.runAndWait()
"""


def _una_palabra_antes(texto, pos):
    """Retrocede una palabra para que al seguir se oiga con algo de contexto."""
    anterior = texto.rfind(" ", 0, max(pos - 1, 0))
    return 0 if anterior < 0 else anterior + 1


class Speaker:
    def __init__(self, rate=130):
        self.rate = rate
        self.proc = None
        self.texto = ""    # texto completo que se está leyendo
        self.pos = 0       # posición de la última palabra que empezó a sonar
        self._desde = 0    # desde dónde se retoma tras una pausa

    @property
    def speaking(self):
        return self.proc is not None and self.proc.poll() is None

    def _leer_posiciones(self, proc, base):
        for linea in proc.stdout:
            if self.proc is not proc:
                break
            try:
                self.pos = base + int(linea)
            except ValueError:
                pass

    def _lanzar(self, desde):
        self._matar()
        proc = subprocess.Popen(
            [sys.executable, "-c", _CODIGO, str(self.rate)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.proc, self.pos = proc, desde
        threading.Thread(target=self._leer_posiciones,
                         args=(proc, desde), daemon=True).start()
        try:
            proc.stdin.write(self.texto[desde:])
            proc.stdin.close()
        except OSError:
            pass

    def _matar(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
        self.proc = None

    def say(self, text):
        """Lee un texto nuevo desde el principio (corta lo anterior)."""
        self.texto = text
        self._lanzar(0)

    def pause(self):
        """Corta la voz y recuerda por dónde iba."""
        if self.speaking:
            self._desde = _una_palabra_antes(self.texto, self.pos)
        else:
            self._desde = 0  # ya había terminado: al seguir se lee entero
        self._matar()

    def resume(self):
        """Sigue leyendo por donde se quedó."""
        self._lanzar(self._desde)

    def stop(self):
        """Corta la voz al instante (por ejemplo, al salir)."""
        self._matar()
