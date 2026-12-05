"""Diagnóstico de la cámara y los gestos: muestra qué ve MediaPipe y cómo clasifica tu mano.

    uv run python diagnostico_camara.py          (q o Esc para salir)
    uv run python diagnostico_camara.py 1        (usa la cámara 1)

Para APUNTAR: mano en vertical, palma hacia la cámara, solo el índice hacia ARRIBA.
No apuntes con el dedo hacia la cámara o la pantalla: la cámara ve el dedo "de frente"
y no puede saber que está estirado.
"""
import sys
import time

import cv2
import mediapipe as mp

try:
    from gestos import Smoother, dedos_extendidos, etiqueta_de
except ImportError as e:
    raise SystemExit(f"gestos.py no es la versión nueva ({e}). "
                     "Copia el gestos.py descargado a esta carpeta.")


def main():
    indice = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    cap = cv2.VideoCapture(indice)
    if not cap.isOpened():
        raise SystemExit(f"No se pudo abrir la cámara {indice}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    manos_mp = mp.solutions.hands
    dibujo = mp.solutions.drawing_utils
    hands = manos_mp.Hands(max_num_hands=2, model_complexity=0,
                           min_detection_confidence=0.7, min_tracking_confidence=0.6)
    voto = Smoother()
    t0, fotogramas, ultimo_print = time.time(), 0, 0.0
    print("Diagnóstico en marcha. Muestra la mano a la cámara. q o Esc para salir.\n")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("La cámara no envía imagen.")
                break
            frame = cv2.flip(frame, 1)
            res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            dedos, punta = [], None
            if res.multi_hand_landmarks:
                for mano in res.multi_hand_landmarks:
                    dibujo.draw_landmarks(frame, mano, manos_mp.HAND_CONNECTIONS)
                    dedos.append(dedos_extendidos(mano.landmark))
                if len(dedos) == 1:
                    p = res.multi_hand_landmarks[0].landmark[8]
                    punta = (round(p.x, 2), round(p.y, 2))
            crudo = etiqueta_de(dedos)
            estable = voto.update(crudo)
            fotogramas += 1
            fps = fotogramas / max(time.time() - t0, 1e-6)

            lineas = [
                f"manos vistas: {len(dedos)}   ({fps:.0f} fps)",
                f"dedos (pulgar,indice,corazon,anular,menique): {dedos}",
                f"postura ahora: {crudo}",
                f"gesto estable: {estable}",
                f"punta del indice: {punta}",
            ]
            for k, txt in enumerate(lineas):
                cv2.putText(frame, txt, (10, 24 + 26 * k), cv2.FONT_HERSHEY_SIMPLEX,
                            0.55, (0, 255, 0) if estable else (0, 200, 255), 2)
            cv2.imshow("Diagnostico (q o Esc para salir)", frame)
            if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                break

            if time.time() - ultimo_print > 0.5:
                ultimo_print = time.time()
                print(f"manos={len(dedos)}  dedos={dedos}  ahora={crudo}  "
                      f"estable={estable}  punta={punta}  fps={fps:.0f}")
    finally:
        hands.close()
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()