"""Interfaz gráfica del asistente (Pygame).

Solo lee el estado del asistente y dibuja: no toma ninguna decisión. Todas las
medidas son relativas al tamaño de la ventana, así que sirve igual en ventana que
en pantalla completa.
"""
import math
import os

import pygame
from PIL import Image

from asistente import FIN, LEYENDO, SELECCION, imagen_de

# ---- Paleta (pastelería) ----
FONDO = (251, 244, 233)
TEXTO = (66, 42, 34)
TEXTO_SUAVE = (134, 108, 96)
ACENTO = (214, 86, 104)
ACENTO_OSCURO = (168, 58, 80)
BLANCO = (255, 255, 255)
PAPEL = (255, 252, 243)
LINEA = (200, 216, 238)
MARGEN = (230, 124, 124)
SOMBRA = (226, 212, 196)
GRIS = (232, 224, 214)

PERMANENCIA = 1.5  # segundos con el cursor sobre una receta para elegirla
COLUMNAS = 3


# ============================================================ texto
_FUENTES = {}
_CACHE_TEXTO = {}


# Se cargan directamente los archivos de fuente de Windows. No se usa
# pygame.font.SysFont ni match_font: en algunos equipos fallan al leer el registro.
_CARPETAS_FUENTES = [
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts"),
    "/usr/share/fonts/truetype/dejavu",  # Linux, por si acaso
]
_FUENTES_NORMAL = ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]
_FUENTES_NEGRITA = ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"]
_FUENTES_MANUSCRITA = ["Inkfree.ttf", "segoepr.ttf", "segoesc.ttf", "comic.ttf"]


def _ruta_fuente(archivos):
    """Primera fuente de la lista que exista en el sistema (None si ninguna)."""
    for carpeta in _CARPETAS_FUENTES:
        for archivo in archivos:
            ruta = os.path.join(carpeta, archivo)
            if os.path.isfile(ruta):
                return ruta
    return None


def fuente(tam, manuscrita=False, negrita=False):
    """Fuente con tildes; la manuscrita se usa en la libreta."""
    clave = (tam, manuscrita, negrita)
    if clave not in _FUENTES:
        if manuscrita:
            archivos = _FUENTES_MANUSCRITA
        elif negrita:
            archivos = _FUENTES_NEGRITA
        else:
            archivos = _FUENTES_NORMAL
        ruta = _ruta_fuente(archivos)
        fnt = pygame.font.Font(ruta, tam)  # ruta None = fuente por defecto de pygame
        if ruta is None and negrita:
            fnt.set_bold(True)
        _FUENTES[clave] = fnt
    return _FUENTES[clave]


def texto_en(s, texto, fnt, color, x, y, alinear="izq"):
    """Dibuja una línea. 'y' es el borde superior; 'x' depende de la alineación."""
    if not texto:
        return
    img = fnt.render(texto, True, color)
    w = img.get_width()
    if alinear == "centro":
        x -= w // 2
    elif alinear == "der":
        x -= w
    s.blit(img, (x, y))


def dividir_texto(texto, fnt, ancho):
    """Parte un texto en líneas que caben en 'ancho' píxeles."""
    lineas = []
    for parrafo in texto.split("\n"):
        actual = ""
        for palabra in parrafo.split():
            prueba = f"{actual} {palabra}".strip()
            if not actual or fnt.size(prueba)[0] <= ancho:
                actual = prueba
            else:
                lineas.append(actual)
                actual = palabra
        lineas.append(actual)
    return lineas


def ajustar_texto(texto, ancho, alto, tam_max, tam_min=20, manuscrita=False):
    """Busca la letra más grande con la que el texto cabe en el recuadro."""
    tam_max = max(tam_max, tam_min)
    clave = (texto, ancho, alto, tam_max, tam_min, manuscrita)
    if clave in _CACHE_TEXTO:
        return _CACHE_TEXTO[clave]
    resultado = None
    for tam in range(tam_max, tam_min - 1, -2):
        fnt = fuente(tam, manuscrita)
        lineas = dividir_texto(texto, fnt, ancho)
        paso = int(fnt.get_height() * 1.2)
        if len(lineas) * paso <= alto:
            resultado = (fnt, lineas, paso)
            break
    if resultado is None:  # no cabe ni con la letra mínima: se usa igualmente
        fnt = fuente(tam_min, manuscrita)
        resultado = (fnt, dividir_texto(texto, fnt, ancho), int(fnt.get_height() * 1.2))
    _CACHE_TEXTO[clave] = resultado
    return resultado


def bloque_texto(s, texto, rect, tam_max, color=TEXTO):
    """Texto centrado en un recuadro, con la letra más grande que quepa."""
    fnt, lineas, paso = ajustar_texto(texto, rect.width, rect.height, tam_max)
    y = rect.y + max(0, (rect.height - len(lineas) * paso) // 2)
    for linea in lineas:
        texto_en(s, linea, fnt, color, rect.centerx, y, "centro")
        y += paso


# ============================================================ imágenes
class Imagenes:
    """Carga las fotos con Pillow (cualquier formato) y guarda las ya escaladas."""

    def __init__(self):
        self._cache = {}

    def obtener(self, ruta, ancho, alto):
        """Foto ajustada para caber entera en ancho x alto, o None si no se puede."""
        if ruta is None:
            return None
        ancho, alto = max(16, ancho // 16 * 16), max(16, alto // 16 * 16)
        clave = (str(ruta), ancho, alto)
        if clave not in self._cache:
            self._cache[clave] = self._cargar(ruta, ancho, alto)
        return self._cache[clave]

    @staticmethod
    def _cargar(ruta, ancho, alto):
        try:
            with Image.open(ruta) as img:
                img = img.convert("RGB")
                escala = min(ancho / img.width, alto / img.height)
                tam = (max(1, round(img.width * escala)), max(1, round(img.height * escala)))
                datos = img.resize(tam, Image.Resampling.LANCZOS).tobytes()
            return pygame.image.frombuffer(datos, tam, "RGB").convert()
        except Exception:
            return None  # si una foto falla, se dibuja un hueco en vez de romper


# ============================================================ menú de recetas
def calcular_tarjetas(ancho, alto, n, columnas=COLUMNAS, abajo_frac=0.10):
    """Rectángulos de las tarjetas de receta, en cuadrícula."""
    filas = math.ceil(n / columnas)
    arriba, abajo = int(alto * 0.15), int(alto * abajo_frac)
    lateral, hueco = int(ancho * 0.05), int(ancho * 0.02)
    t_ancho = (ancho - 2 * lateral - hueco * (columnas - 1)) // columnas
    t_alto = (alto - arriba - abajo - hueco * (filas - 1)) // filas
    rects = []
    for i in range(n):
        fila, col = divmod(i, columnas)
        rects.append(pygame.Rect(lateral + col * (t_ancho + hueco),
                                 arriba + fila * (t_alto + hueco), t_ancho, t_alto))
    return rects


class Permanencia:
    """Elige una opción cuando el cursor se queda sobre ella el tiempo indicado.

    Se 'arma' cuando el cursor sale de las tarjetas o se mueve un poco; así no se
    elige nada solo porque el cursor ya estuviera encima al aparecer el menú.
    """

    def __init__(self, segundos=PERMANENCIA):
        self.segundos = segundos
        self.reiniciar()

    def reiniciar(self):
        self.actual = None    # tarjeta bajo el cursor (para resaltarla)
        self.desde = 0.0
        self.progreso = 0.0   # 0..1
        self.armado = False
        self._origen = None

    def actualizar(self, pos, rects, ahora):
        """Devuelve el índice elegido (una sola vez) o None."""
        hover = None if pos is None else next(
            (i for i, r in enumerate(rects) if r.collidepoint(pos)), None)
        if self._origen is None and pos is not None:
            self._origen = pos
        if not self.armado and (hover is None or math.dist(pos, self._origen) > 40):
            self.armado = True
            self.desde = ahora
        if hover != self.actual:
            self.actual, self.desde = hover, ahora
        if hover is None or not self.armado:
            self.progreso = 0.0
            return None
        self.progreso = min((ahora - self.desde) / self.segundos, 1.0)
        if self.progreso >= 1.0:
            self.reiniciar()  # evita elegir dos veces
            return hover
        return None


# ============================================================ pantallas
def marco(s, rect, radio=16, relleno=BLANCO):
    """Recuadro con sombra suave."""
    pygame.draw.rect(s, SOMBRA, rect.move(0, 6), border_radius=radio)
    pygame.draw.rect(s, relleno, rect, border_radius=radio)


class Interfaz:
    def __init__(self, recetas):
        self.recetas = list(recetas.values())
        self.platos = {r["id"]: imagen_de(r) for r in self.recetas}
        self.imagenes = Imagenes()
        self.menu = Permanencia()
        self.con_camara = False  # con cámara hay una franja inferior más alta

    @property
    def _base(self):
        """Fracción de la altura donde termina el contenido (debajo, la franja inferior)."""
        return 0.79 if self.con_camara else 0.87

    def rects_tarjetas(self, tam):
        """Rectángulos de las tarjetas de receta para una ventana de tamaño 'tam'."""
        return calcular_tarjetas(tam[0], tam[1], len(self.recetas),
                                 abajo_frac=0.21 if self.con_camara else 0.10)

    def tarjeta_en(self, pos, tam):
        """Índice de la tarjeta que contiene 'pos', o None."""
        return next((i for i, r in enumerate(self.rects_tarjetas(tam))
                     if r.collidepoint(pos)), None)

    # ---- punto de entrada ----
    def dibujar(self, s, bot, cursor=None, camara=None, gesto="", progreso=0.0, aviso=""):
        """camara: miniatura (Surface) o None · gesto: texto del gesto que se hace ·
        progreso: 0..1 de la permanencia · aviso: mensaje de estado de la cámara."""
        s.fill(FONDO)
        if bot.state == SELECCION:
            self._menu(s)
        elif bot.state == LEYENDO and bot.index == 0:
            self._ingredientes(s, bot)
        else:
            self._paso(s, bot)
        self._pie(s, bot, camara, gesto, progreso, aviso)
        self._cursor(s, cursor)

    # ---- piezas comunes ----
    def _foto(self, s, ruta, caja):
        """Foto entera (sin recortar) y centrada dentro de la caja."""
        img = self.imagenes.obtener(ruta, caja.width, caja.height)
        if img is None:
            pygame.draw.rect(s, GRIS, caja, border_radius=10)
            fnt = fuente(max(18, caja.height // 10))
            texto_en(s, "Sin imagen", fnt, TEXTO_SUAVE, caja.centerx,
                     caja.centery - fnt.get_height() // 2, "centro")
            return
        w, h = img.get_size()
        s.blit(img, (caja.centerx - w // 2, caja.centery - h // 2))

    def _cabecera(self, s, titulo, pausa):
        ancho, alto = s.get_size()
        texto_en(s, titulo, fuente(int(alto * 0.06), negrita=True), TEXTO,
                 int(ancho * 0.05), int(alto * 0.03))
        if pausa:
            fp = fuente(int(alto * 0.04), negrita=True)
            w = fp.size("PAUSA")[0] + 44
            r = pygame.Rect(ancho - int(ancho * 0.05) - w, int(alto * 0.03),
                            w, fp.get_height() + 16)
            pygame.draw.rect(s, ACENTO, r, border_radius=r.height // 2)
            texto_en(s, "PAUSA", fp, BLANCO, r.centerx, r.y + 8, "centro")

    def _leyenda(self, bot):
        if not self.con_camara:  # sin cámara: teclado
            if bot.state == SELECCION:
                return ("Deja el cursor sobre una receta o pulsa su número   ·   "
                        "F11 pantalla completa   ·   Esc salir")
            if bot.state == FIN:
                return "S elegir otra receta   ·   A volver al último paso"
            if bot.index == 0:
                return ("S empezar   ·   A elegir otra receta   ·   R repetir   ·   "
                        "P pausa   ·   K seguir")
            return ("S siguiente   ·   A anterior   ·   R repetir   ·   "
                    "P pausa   ·   K seguir")
        palma = "seguir" if bot.paused else "pausa"  # con gestos, la palma alterna
        if bot.state == SELECCION:
            return "Apunta con un dedo a una receta, o muestra su número con las dos manos"
        if bot.state == FIN:
            return "1 dedo: elegir otra receta   ·   2 dedos: volver al último paso"
        if bot.index == 0:
            return (f"1 dedo: empezar   ·   2 dedos: elegir otra receta   ·   "
                    f"pulgar: repetir   ·   palma: {palma}")
        return (f"1 dedo: siguiente   ·   2 dedos: anterior   ·   "
                f"pulgar: repetir   ·   palma: {palma}")

    def _pie(self, s, bot, camara=None, gesto="", progreso=0.0, aviso=""):
        ancho, alto = s.get_size()
        leyenda = self._leyenda(bot)
        if not self.con_camara:
            texto_en(s, leyenda, fuente(int(alto * 0.032)), TEXTO_SUAVE,
                     ancho // 2, alto - int(alto * 0.065), "centro")
            return

        # ---- franja inferior con cámara: leyenda y estado a la izquierda, miniatura a la derecha
        banda_y = int(alto * self._base)
        banda = alto - banda_y
        h = banda - 24
        w = int(h * 4 / 3)
        mini = pygame.Rect(ancho - int(ancho * 0.03) - w, alto - h - 12, w, h)
        pygame.draw.rect(s, BLANCO, pygame.Rect(mini.x - 5, mini.y - 5, mini.width + 10,
                                                mini.height + 10), border_radius=10)
        if camara is not None:
            cw, ch = camara.get_size()
            esc = min(mini.width / cw, mini.height / ch)
            tam = (max(1, int(cw * esc)), max(1, int(ch * esc)))
            s.blit(pygame.transform.smoothscale(camara, tam),
                   (mini.centerx - tam[0] // 2, mini.centery - tam[1] // 2))
        else:
            pygame.draw.rect(s, GRIS, mini, border_radius=6)

        x0 = int(ancho * 0.05)
        libre = mini.x - 24 - x0
        tam_f = int(alto * 0.032)
        fnt = fuente(tam_f)
        while tam_f > 12 and fnt.size(leyenda)[0] > libre:  # que la leyenda quepa
            tam_f -= 1
            fnt = fuente(tam_f)
        texto_en(s, leyenda, fnt, TEXTO_SUAVE, x0, banda_y + int(banda * 0.16))

        y = banda_y + int(banda * 0.50)
        fe = fuente(int(alto * 0.036), negrita=True)
        if aviso:
            texto_en(s, aviso, fuente(int(alto * 0.032)), ACENTO_OSCURO, x0, y)
        elif gesto:
            texto_en(s, f"Gesto: {gesto}", fe, TEXTO, x0, y)
        else:
            texto_en(s, "Muestra un gesto a la cámara", fuente(int(alto * 0.032)),
                     TEXTO_SUAVE, x0, y)
        pista = pygame.Rect(x0, y + fe.get_height() + 10, min(libre, int(ancho * 0.30)), 12)
        pygame.draw.rect(s, GRIS, pista, border_radius=6)
        llena = int(pista.width * progreso) if gesto else 0
        if llena > 0:
            pygame.draw.rect(s, ACENTO, pygame.Rect(pista.x, pista.y, llena, 12),
                             border_radius=6)

    def _cursor(self, s, pos):
        if pos is None:
            return
        pygame.draw.circle(s, ACENTO_OSCURO, pos, 16, 3)
        pygame.draw.circle(s, ACENTO, pos, 5)

    # ---- selección de receta: la carta ----
    def _menu(self, s):
        ancho, alto = s.get_size()
        texto_en(s, "Seleccione receta", fuente(int(alto * 0.075), negrita=True),
                 ACENTO_OSCURO, ancho // 2, int(alto * 0.03), "centro")
        rects = self.rects_tarjetas((ancho, alto))
        for i, (receta, r) in enumerate(zip(self.recetas, rects)):
            activa = self.menu.actual == i
            marco(s, r, 18, BLANCO)
            pygame.draw.rect(s, ACENTO if activa else SOMBRA, r,
                             width=5 if activa else 2, border_radius=18)

            # nombre (se reduce si es largo)
            nombre_h = int(r.height * 0.17)
            tam = max(14, int(nombre_h * 0.72))
            fn = fuente(tam, negrita=True)
            while tam > 14 and fn.size(receta["nombre"])[0] > r.width - 30:
                tam -= 2
                fn = fuente(tam, negrita=True)
            texto_en(s, receta["nombre"], fn, TEXTO, r.centerx,
                     r.y + (nombre_h - fn.get_height()) // 2 + 6, "centro")

            # foto del plato
            caja = pygame.Rect(r.x + 14, r.y + nombre_h + 6,
                               r.width - 28, r.height - nombre_h - 6 - 28)
            self._foto(s, self.platos.get(receta["id"]), caja)

            # número (para elegir con el teclado o con los dedos)
            cx, cy = caja.x + 28, caja.y + 28
            pygame.draw.circle(s, ACENTO, (cx, cy), 23)
            fb = fuente(26, negrita=True)
            texto_en(s, str(i + 1), fb, BLANCO, cx, cy - fb.get_height() // 2, "centro")

            # barra de permanencia
            if activa:
                pista = pygame.Rect(r.x + 14, r.bottom - 22, r.width - 28, 10)
                pygame.draw.rect(s, GRIS, pista, border_radius=5)
                llena = int(pista.width * self.menu.progreso)
                if llena > 0:
                    pygame.draw.rect(s, ACENTO, pygame.Rect(pista.x, pista.y, llena, 10),
                                     border_radius=5)

    # ---- ingredientes: la libreta ----
    def _ingredientes(self, s, bot):
        ancho, alto = s.get_size()
        receta = bot.recipes[bot.key]
        items = receta["ingredientes"]
        self._cabecera(s, bot.titulo, bot.paused)

        nota = pygame.Rect(int(ancho * 0.05), int(alto * 0.15), int(ancho * 0.52),
                           int(alto * (self._base - 0.15)))
        marco(s, nota, 10, PAPEL)
        linea = min(int(alto * 0.062), int(nota.height * 0.92 / (len(items) + 2)))

        y = nota.y + 2 * linea                      # renglones
        while y < nota.bottom - 12:
            pygame.draw.line(s, LINEA, (nota.x + 10, y), (nota.right - 14, y), 2)
            y += linea
        x_margen = nota.x + int(nota.width * 0.12)  # margen rojo
        pygame.draw.line(s, MARGEN, (x_margen, nota.y + 8), (x_margen, nota.bottom - 8), 3)
        for k in range(1, 9):                       # agujeros de la espiral
            cy = nota.y + int(nota.height * k / 9)
            pygame.draw.circle(s, FONDO, (nota.x + 4, cy), 9)
            pygame.draw.circle(s, SOMBRA, (nota.x + 4, cy), 9, 2)

        x_texto = x_margen + 50
        disponible = nota.right - x_texto - 24
        tam = max(14, int(linea * 0.85))
        fnt = fuente(tam, manuscrita=True)
        while tam > 14 and max(fnt.size(t)[0] for t in items) > disponible:
            tam -= 2
            fnt = fuente(tam, manuscrita=True)

        ft = fuente(max(16, int(linea * 1.1)), manuscrita=True)
        texto_en(s, "Ingredientes", ft, ACENTO_OSCURO, x_margen + 24,
                 nota.y + 2 * linea - ft.get_height() + 6)
        for i, item in enumerate(items):
            base = nota.y + (3 + i) * linea
            pygame.draw.circle(s, ACENTO, (x_margen + 32, int(base - linea * 0.38)),
                               max(4, linea // 9))
            texto_en(s, item, fnt, TEXTO, x_texto, base - fnt.get_height() + 8)

        pol = pygame.Rect(int(ancho * 0.62), int(alto * 0.18), int(ancho * 0.32),
                          int(alto * (self._base - 0.25)))
        marco(s, pol, 8, BLANCO)
        caja = pygame.Rect(pol.x + 16, pol.y + 16, pol.width - 32,
                           pol.height - 32 - int(pol.height * 0.13))
        self._foto(s, bot.imagen, caja)
        fn = fuente(int(alto * 0.05), manuscrita=True)
        texto_en(s, receta["nombre"], fn, TEXTO, pol.centerx,
                 pol.bottom - int(pol.height * 0.115) - fn.get_height() // 2, "centro")

    # ---- un paso (o el final): foto grande y texto grande ----
    def _paso(self, s, bot):
        ancho, alto = s.get_size()
        self._cabecera(s, bot.titulo, bot.paused)

        total = len(bot.etapas) - 1
        if bot.state == LEYENDO and total > 0:
            pista = pygame.Rect(int(ancho * 0.05), int(alto * 0.118), int(ancho * 0.90), 10)
            pygame.draw.rect(s, SOMBRA, pista, border_radius=5)
            llena = int(pista.width * bot.index / total)
            if llena > 0:
                pygame.draw.rect(s, ACENTO, pygame.Rect(pista.x, pista.y, llena, 10),
                                 border_radius=5)

        foto = pygame.Rect(int(ancho * 0.05), int(alto * 0.16), int(ancho * 0.45),
                           int(alto * (self._base - 0.16)))
        marco(s, foto, 16, BLANCO)
        self._foto(s, bot.imagen, pygame.Rect(foto.x + 14, foto.y + 14,
                                              foto.width - 28, foto.height - 28))

        panel = pygame.Rect(int(ancho * 0.53), int(alto * 0.16), int(ancho * 0.42),
                            int(alto * (self._base - 0.16)))
        marco(s, panel, 16, PAPEL)
        bloque_texto(s, bot.texto,
                     pygame.Rect(panel.x + 30, panel.y + 24, panel.width - 60, panel.height - 48),
                     int(alto * 0.085))