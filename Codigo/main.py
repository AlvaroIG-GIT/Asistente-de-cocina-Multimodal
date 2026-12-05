"""Asistente de cocina manos libres: ventana principal.

    python main.py                  gestos + voz + teclado
    python main.py --sin-camara     sin cámara (voz y teclado)
    python main.py --sin-voz        sin micrófono (gestos y teclado)
    python main.py --auriculares    con auriculares: la voz escucha también mientras el asistente habla
    python main.py --camara 1       usa otra cámara        python main.py --mic 2   usa otro micrófono

Cada acción se puede dar de TRES formas (la leyenda de abajo las muestra todas):
    Acción                gesto             tecla         palabra
    Siguiente / empezar   1 dedo            S o →         «siguiente»
    Anterior              2 dedos           A o ←         «anterior»
    Repetir               pulgar            R             «repetir»
    Pausa                 palma abierta     P             «pausa» o «pausar»
    Seguir                palma abierta     K             «seguir»
    Salir (al final)      palma 1,5 s       Esc           «salir»
    Elegir receta         apuntar con 1 dedo o 2 manos = nº  teclas 1-6   el nombre de la receta
Además: F11 pantalla completa · Esc salir.
"""
import sys
import time
from types import SimpleNamespace

import pygame

from asistente import FIN, SELECCION, Assistant, load_recipes
from gestos import Camara, ControlGestos
from habla import Speaker
from interfaz import Interfaz

TAM_VENTANA = (1280, 720)
PAUSA_ENTRE_ORDENES = 0.7  # tras una orden, la voz no admite otra durante este tiempo
TECLAS = {
    pygame.K_s: "NEXT", pygame.K_RIGHT: "NEXT",
    pygame.K_a: "PREV", pygame.K_LEFT: "PREV",
    pygame.K_r: "REPEAT",
    pygame.K_p: "PAUSE",
    pygame.K_k: "RESUME",
}


def leer_argumentos():
    args = sys.argv[1:]

    def numero(opcion):
        if opcion not in args:
            return None
        try:
            return int(args[args.index(opcion) + 1])
        except (IndexError, ValueError):
            raise SystemExit(f"Uso: python main.py {opcion} <número>")

    return SimpleNamespace(
        sin_camara="--sin-camara" in args, sin_voz="--sin-voz" in args,
        auriculares="--auriculares" in args,
        camara=numero("--camara") or 0, mic=numero("--mic"))


def aplicar(ev, bot, voz, ui, control):
    """Convierte lo que devuelve el asistente en voz, y reinicia menú y gestos."""
    if ev == "SPEAK":
        voz.say(bot.spoken)
    elif ev == "STOP":
        voz.pause()
    elif ev == "RESUME":
        voz.resume()
    if ev is not None:
        ui.menu.reiniciar()
        control.rearmar()  # el gesto que se mantiene no cuenta hasta que se suelte


def ejecutar(accion, bot, claves):
    """Acción de un gesto -> orden al asistente. La palma alterna pausa y seguir."""
    tipo, valor = accion
    if tipo == "SELECT":
        return bot.handle("SELECT", claves[valor])
    if valor == "PAUSE" and bot.paused:
        valor = "RESUME"
    return bot.handle(valor)


def miniatura(res):
    """Fotograma de la cámara como superficie de pygame (o None)."""
    if res is None or not res.imagen:
        return None
    return pygame.image.frombuffer(res.imagen, res.tam, "RGB").convert()


def iniciar_voz(recetas, bot, voz, opciones):
    """Arranca la voz de entrada, o explica por qué no puede y sigue sin ella."""
    from voz import Escucha, buscar_modelo

    modelo = buscar_modelo()
    if modelo is None:
        print("Voz de entrada desactivada: no encuentro el modelo de Vosk. Descomprime "
              "vosk-model-small-es-0.42 junto a main.py (instrucciones en el README).")
        return None
    try:
        import sounddevice  # noqa: F401
        import vosk  # noqa: F401
    except ImportError as e:
        print(f"Voz de entrada desactivada: falta instalar «{e.name}» "
              "(uv pip install vosk sounddevice).")
        return None
    escucha = Escucha(modelo, recetas, lambda: (bot.state, voz.speaking),
                      auriculares=opciones.auriculares, dispositivo=opciones.mic)
    escucha.start()
    return escucha


def estado_voz(escucha, bot, voz, auriculares, ahora):
    """Texto corto con lo que está haciendo la voz de entrada."""
    if escucha is None:
        return ""
    if not escucha.activa:
        return "Voz: iniciando micrófono…"
    oido, cuando = escucha.oido
    if oido and ahora - cuando < 2.0:
        return f"Voz: he oído «{oido}»"
    hablando = voz.speaking and not auriculares
    if bot.state in (SELECCION, FIN) and hablando:
        return "Voz: espera a que termine de leer"
    if bot.state == SELECCION:
        return "Voz: di el nombre de una receta"
    if bot.state == FIN:
        return "Voz: «siguiente», «anterior» o «salir»"
    if hablando:
        return "Voz: di «pausa» (todas las órdenes con auriculares)"
    return "Voz: te escucho"


def main():
    opciones = leer_argumentos()
    pygame.init()
    pygame.display.set_caption("Asistente de cocina")
    pygame.display.set_mode(TAM_VENTANA, pygame.RESIZABLE)
    pygame.mouse.set_visible(False)  # el cursor lo dibuja la interfaz

    recetas = load_recipes()
    claves = list(recetas)
    bot = Assistant(recetas)
    voz = Speaker()
    ui = Interfaz(recetas)
    control = ControlGestos()
    reloj = pygame.time.Clock()
    completa = False
    ultima_orden = 0.0

    camara = None
    if not opciones.sin_camara:
        camara = Camara(opciones.camara)
        camara.start()
        ui.con_camara = True

    escucha = None if opciones.sin_voz else iniciar_voz(recetas, bot, voz, opciones)
    ui.con_voz = escucha is not None

    aplicar("SPEAK", bot, voz, ui, control)  # dice "Seleccione receta..."
    try:
        while True:
            pantalla = pygame.display.get_surface()
            for evento in pygame.event.get():
                if evento.type == pygame.QUIT:
                    return
                if evento.type == pygame.KEYDOWN:
                    if evento.key == pygame.K_ESCAPE:
                        return
                    if evento.key == pygame.K_F11:
                        completa = not completa
                        if completa:
                            pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                        else:
                            pygame.display.set_mode(TAM_VENTANA, pygame.RESIZABLE)
                    elif evento.key in TECLAS:
                        ev = bot.handle(TECLAS[evento.key])
                        aplicar(ev, bot, voz, ui, control)
                        ultima_orden = time.monotonic() if ev else ultima_orden
                    elif pygame.K_1 <= evento.key <= pygame.K_9:
                        n = evento.key - pygame.K_1
                        if n < len(claves):
                            ev = bot.handle("SELECT", claves[n])
                            aplicar(ev, bot, voz, ui, control)
                            ultima_orden = time.monotonic() if ev else ultima_orden
                elif evento.type == pygame.MOUSEBUTTONDOWN and bot.state == SELECCION:
                    n = ui.tarjeta_en(evento.pos, pygame.display.get_surface().get_size())
                    if n is not None:
                        aplicar(bot.handle("SELECT", claves[n]), bot, voz, ui, control)

            pantalla = pygame.display.get_surface()
            ahora = time.monotonic()

            # ---- voz de entrada: las mismas órdenes que los gestos ----
            if escucha is not None and escucha.error:
                print(f"Voz de entrada no disponible ({escucha.error}). Sigo con gestos y teclado.")
                escucha, ui.con_voz = None, False
            if escucha is not None:
                for tipo, valor in escucha.pendientes():
                    if ahora - ultima_orden < PAUSA_ENTRE_ORDENES:
                        continue  # evita órdenes duplicadas (voz + gesto a la vez)
                    if tipo == "SELECT":
                        ev = bot.handle("SELECT", valor)
                    elif valor == "EXIT":
                        if bot.state == FIN:
                            return  # «salir» al terminar la receta, como Esc
                        continue
                    else:
                        ev = bot.handle(valor)
                    aplicar(ev, bot, voz, ui, control)
                    if ev is not None:
                        ultima_orden = ahora

            # ---- cámara y gestos ----
            if camara is not None and camara.error and ui.con_camara:
                print(f"Cámara no disponible ({camara.error}). Sigo con voz y teclado.")
                ui.con_camara = False
            usa_camara = camara is not None and not camara.error

            res = camara.ultimo() if usa_camara else None
            gesto, progreso = "", 0.0
            if usa_camara:
                salida = control.actualizar(res, bot.state, len(claves),
                                            pantalla.get_size(), ahora)
                if salida.accion == ("CMD", "EXIT"):
                    return  # palma abierta al terminar la receta: sale, como Esc
                if salida.accion:
                    ev = ejecutar(salida.accion, bot, claves)
                    aplicar(ev, bot, voz, ui, control)
                    if ev is not None:
                        ultima_orden = ahora
                gesto, progreso = salida.texto, salida.progreso
                if gesto == "Pausa" and bot.paused:
                    gesto = "Seguir"
                cursor = salida.cursor
            else:
                cursor = pygame.mouse.get_pos()

            if bot.state == SELECCION:
                elegida = ui.menu.actualizar(cursor, ui.rects_tarjetas(pantalla.get_size()), ahora)
                if elegida is not None:
                    aplicar(bot.handle("SELECT", claves[elegida]), bot, voz, ui, control)
                if usa_camara and bot.state == SELECCION and cursor is not None and not gesto:
                    gesto, progreso = "Apuntando", ui.menu.progreso

            aviso = "Iniciando cámara…" if usa_camara and not camara.activa else ""
            texto_voz = estado_voz(escucha, bot, voz, opciones.auriculares, ahora)
            ui.dibujar(pantalla, bot, cursor, miniatura(res), gesto, progreso, aviso, texto_voz)
            pygame.display.flip()
            reloj.tick(60)
    finally:
        if camara is not None:
            camara.detener()
        if escucha is not None:
            escucha.detener()
        voz.stop()
        pygame.quit()


if __name__ == "__main__":
    main()
