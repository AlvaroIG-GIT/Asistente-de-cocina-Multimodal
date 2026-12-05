"""Diagnóstico del micrófono y de la voz de entrada.

    uv run python diagnostico_voz.py          lista los micrófonos y escucha las órdenes
    uv run python diagnostico_voz.py 2        usa el micrófono número 2

Di: siguiente, anterior, repetir, pausa, pausar, seguir, salir... (Ctrl+C para salir).
La barra de volumen debe moverse cuando hablas; si no se mueve, ese no es tu micrófono.
"""
import json
import queue
import sys

import numpy as np
import sounddevice as sd
from vosk import KaldiRecognizer, Model, SetLogLevel

from voz import ORDENES, buscar_modelo


def main():
    print("Micrófonos disponibles:")
    predeterminado = sd.default.device[0]
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0:
            marca = "   <- predeterminado" if i == predeterminado else ""
            print(f"  {i}: {d['name']}{marca}")
    dispositivo = int(sys.argv[1]) if len(sys.argv) > 1 else None

    ruta = buscar_modelo()
    if ruta is None:
        raise SystemExit("\nNo encuentro el modelo de Vosk. Descomprime vosk-model-small-es-0.42 "
                         "en la carpeta del proyecto (junto a main.py).")
    SetLogLevel(-1)
    frases = sorted({f for lista in ORDENES.values() for f in lista})
    rec = KaldiRecognizer(Model(str(ruta)), 16000, json.dumps(frases + ["[unk]"], ensure_ascii=False))
    rec.SetWords(True)
    audio = queue.Queue()

    def captar(indata, frames, tiempo, estado):
        audio.put(bytes(indata))

    print(f"\nModelo: {ruta.name}. Di una orden (Ctrl+C para salir).\n")
    try:
        with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16",
                               channels=1, device=dispositivo, callback=captar):
            while True:
                try:
                    datos = audio.get(timeout=0.5)  # con tiempo límite, para poder cerrar con Ctrl+C
                except queue.Empty:
                    continue
                nivel = float(np.sqrt(np.mean(np.frombuffer(datos, dtype=np.int16)
                                              .astype(np.float32) ** 2)))
                print(f"\rvolumen: {'#' * min(40, int(nivel / 150)):<40}", end="", flush=True)
                if rec.AcceptWaveform(datos):
                    resultado = json.loads(rec.Result())
                    texto = resultado.get("text", "")
                    if texto:
                        confs = [p.get("conf", 1.0) for p in resultado.get("result", [])]
                        seguridad = min(confs) if confs else 1.0
                        print(f"\r{' ' * 60}\rOí: «{texto}»   (seguridad {seguridad:.2f})")
    except KeyboardInterrupt:
        print("\nFin del diagnóstico.")


if __name__ == "__main__":
    main()