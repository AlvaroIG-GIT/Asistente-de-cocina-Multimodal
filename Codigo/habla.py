import queue
import threading


class Speaker:
    """Síntesis de voz en segundo plano con pausa y continuación inmediata."""

    def __init__(self, rate=175):
        self.speaking = False
        self._q = queue.Queue()
        self._cancel = threading.Event()
        self._rate = rate
        self._paused = False
        self._sapi = None
        self._engine = None
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _init_backend(self):
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            self._sapi = win32com.client.Dispatch("SAPI.SpVoice")
            self._sapi.Rate = 1
            return
        except Exception as e:
            print(f"[Speaker SAPI]: {e}")
            self._sapi = None
        try:
            import pyttsx3
            eng = pyttsx3.init()
            eng.setProperty("rate", self._rate)
            self._engine = eng
        except Exception as e:
            print(f"[Speaker pyttsx3]: {e}")
            self._engine = None

    def _vaciar_cola(self):
        while True:
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def _cortar_actual(self):
        self._cancel.set()
        self._paused = False
        try:
            if self._sapi is not None:
                try:
                    self._sapi.Resume()
                except Exception:
                    pass
                self._sapi.Speak("", 2)
            elif self._engine is not None:
                self._engine.stop()
        except Exception:
            pass
        self.speaking = False

    def _aplicar_pausa(self):
        self._paused = True
        self.speaking = False
        try:
            if self._sapi is not None:
                self._sapi.Pause()
            elif self._engine is not None:
                self._engine.stop()
        except Exception:
            pass

    def _aplicar_reanudar(self):
        if not self._paused:
            return
        self._cancel.clear()
        self._paused = False
        try:
            if self._sapi is not None:
                self._sapi.Resume()
                self.speaking = True
        except Exception as e:
            print(f"[Speaker resume error]: {e}")
            self.speaking = False

    def _hablar(self, texto):
        if not texto:
            return
        self._cancel.clear()
        self._paused = False
        self.speaking = True
        try:
            if self._sapi is not None:
                self._sapi.Resume()
                self._sapi.Speak("", 2)
                self._sapi.Speak(texto, 1)
            elif self._engine is not None:
                self._engine.say(texto)
                self._engine.runAndWait()
                self.speaking = False
        except Exception as e:
            print(f"[Speaker error]: {e}")
            self.speaking = False

    def _loop(self):
        self._init_backend()
        while True:
            timeout = 0.05 if (self._sapi is not None and (self.speaking or self._paused)) else None
            try:
                accion, texto = self._q.get(timeout=timeout)
                if accion == "SAY":
                    self._cortar_actual()
                    self._hablar(texto)
                elif accion == "STOP":
                    self._cortar_actual()
                elif accion == "PAUSE":
                    self._aplicar_pausa()
                elif accion == "RESUME":
                    self._aplicar_reanudar()
            except queue.Empty:
                pass

            if self._sapi is not None and self.speaking and not self._paused:
                if self._cancel.is_set():
                    try:
                        self._sapi.Resume()
                    except Exception:
                        pass
                    self._sapi.Speak("", 2)
                    self.speaking = False
                elif self._sapi.WaitUntilDone(10):
                    self.speaking = False
                    self._paused = False

    def say(self, texto):
        self._cortar_actual()
        self._vaciar_cola()
        self._q.put(("SAY", texto))

    def stop(self):
        self._cortar_actual()
        self._vaciar_cola()
        self._q.put(("STOP", ""))

    def pause(self):
        self._q.put(("PAUSE", ""))

    def resume(self):
        self._q.put(("RESUME", ""))
