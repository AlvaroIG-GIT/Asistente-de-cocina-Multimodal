"""Asistente de cocina manos libres: ventana principal.

    python main.py                 con cámara: tu dedo mueve el cursor y los gestos dan las órdenes
    python main.py --sin-camara    solo teclado y ratón
    python main.py --camara 1      usa otra cámara

Gestos (con cámara):
    Selección:  un dedo apunta a una receta (se elige al mantenerlo ~1,5 s),
                o dos manos con su número en dedos (1 a 6) durante 1 s.
    Receta:     1 dedo siguiente · 2 dedos anterior · pulgar repetir · palma pausa
                (con la voz en pausa, la palma vuelve a seguir por donde iba).

El teclado siempre funciona:
    S o ->  siguiente      A o <-  anterior     R repetir
    P pausa                K seguir             1-6 elegir receta
    F11 pantalla completa  Esc salir
"""
import sys
import time

import pygame

from asistente import SELECCION, Assistant, load_recipes
from gestos import Camara, ControlGestos
from habla import Speaker
from interfaz import Interfaz

TAM_VENTANA = (1280, 720)
TECLAS = {
    pygame.K_s: "NEXT", pygame.K_RIGHT: "NEXT",
    pygame.K_a: "PREV", pygame.K_LEFT: "PREV",
    pygame.K_r: "REPEAT",
    pygame.K_p: "PAUSE",
    pygame.K_k: "RESUME",
}


def leer_argumentos():
    """Devuelve (sin_camara, indice_de_camara)."""
    args = sys.argv[1:]
    indice = 0
    if "--camara" in args:
        try:
            indice = int(args[args.index("--camara") + 1])
        except (IndexError, ValueError):
            raise SystemExit("Uso: python main.py --camara <número>")
    return "--sin-camara" in args, indice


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


def main():
    sin_camara, indice = leer_argumentos()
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

    camara = None
    if not sin_camara:
        camara = Camara(indice)
        camara.start()
        ui.con_camara = True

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
                        aplicar(bot.handle(TECLAS[evento.key]), bot, voz, ui, control)
                    elif pygame.K_1 <= evento.key <= pygame.K_9:
                        n = evento.key - pygame.K_1
                        if n < len(claves):
                            aplicar(bot.handle("SELECT", claves[n]), bot, voz, ui, control)
                elif evento.type == pygame.MOUSEBUTTONDOWN and bot.state == SELECCION:
                    n = ui.tarjeta_en(evento.pos, pygame.display.get_surface().get_size())
                    if n is not None:
                        aplicar(bot.handle("SELECT", claves[n]), bot, voz, ui, control)

            pantalla = pygame.display.get_surface()
            ahora = time.monotonic()

            # si la cámara falla, se sigue con teclado y ratón
            if camara is not None and camara.error and ui.con_camara:
                print(f"Cámara no disponible ({camara.error}). Sigo con teclado y ratón.")
                ui.con_camara = False
            usa_camara = camara is not None and not camara.error

            res = camara.ultimo() if usa_camara else None
            gesto, progreso = "", 0.0
            if usa_camara:
                salida = control.actualizar(res, bot.state, len(claves),
                                            pantalla.get_size(), ahora)
                if salida.accion:
                    aplicar(ejecutar(salida.accion, bot, claves), bot, voz, ui, control)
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

            aviso = ""
            if usa_camara and not camara.activa:
                aviso = "Iniciando cámara…"

            ui.dibujar(pantalla, bot, cursor, miniatura(res), gesto, progreso, aviso)
            pygame.display.flip()
            reloj.tick(60)
    finally:
        if camara is not None:
            camara.detener()
        voz.stop()
        pygame.quit()


if __name__ == "__main__":
    main()