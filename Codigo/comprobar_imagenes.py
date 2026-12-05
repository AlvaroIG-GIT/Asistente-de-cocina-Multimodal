
import json
import re
from pathlib import Path

SELECCION, LEYENDO, FIN = "SELECCION", "LEYENDO", "FIN"
RECETAS_ARCHIVO = Path(__file__).resolve().parent / "recetas.json"
IMAGENES_DIR = Path(__file__).resolve().parent / "imagenes"
EXTENSIONES = (".jpg", ".jpeg", ".png")


def load_recipes(path=RECETAS_ARCHIVO):
    """Carga todas las recetas de un único archivo, en el orden de la lista."""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return {receta["id"]: receta for receta in data}


def ruta_imagen(receta_id, numero=None):
    """Convención: imagenes/<id>/<id>.jpg (plato) e imagenes/<id>/<id>_<n>.jpg (paso n).
    Devuelve la ruta, o None si no existe."""
    base = receta_id if numero is None else f"{receta_id}_{numero}"
    for ext in EXTENSIONES:
        ruta = IMAGENES_DIR / receta_id / f"{base}{ext}"
        if ruta.is_file():
            return ruta
    return None


def _buscar(receta_id, nombre):
    """Busca un archivo por nombre en imagenes/<id>/ y, si no, en imagenes/."""
    for carpeta in (IMAGENES_DIR / receta_id, IMAGENES_DIR):
        ruta = carpeta / nombre
        if ruta.is_file():
            return ruta
    return None


def imagen_de(receta, numero=None):
    """Imagen del plato (numero=None) o del paso <numero>.
    Primero el nombre escrito en el JSON ('imagen'); si no existe, la convención."""
    if numero is None:
        explicito = receta.get("imagen")
    else:
        paso = receta["pasos"][numero - 1]
        explicito = paso.get("imagen") if isinstance(paso, dict) else None
    if explicito:
        ruta = _buscar(receta["id"], explicito)
        if ruta:
            return ruta
    return ruta_imagen(receta["id"], numero)


def to_spoken(texto):
    """Mismo texto que la pantalla, con arreglos solo de pronunciación."""
    hablado = re.sub(r"\b1\b(?=\s+\w*a\b)", "una", texto)  # 1 cucharada
    hablado = re.sub(r"\b1\b", "un", hablado)               # 1 litro
    return hablado.replace("ousse", "us")                    # mousse -> mus


def _lista_natural(items):
    """['a', 'b', 'c'] -> 'a, b y c'."""
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " y " + items[-1]


def build_stages(receta):
    """Etapa 0 = ingredientes (se genera desde la lista); después, los pasos.
    Si a un paso le falta su imagen, se usa la foto del plato."""
    plato = imagen_de(receta)
    texto = (f"{receta['nombre']}. Ingredientes: "
             f"{_lista_natural(receta['ingredientes'])}.")
    etapas = [{"texto": texto, "imagen": plato}]
    for n, paso in enumerate(receta["pasos"], 1):
        texto_paso = paso["texto"] if isinstance(paso, dict) else paso
        etapas.append({"texto": texto_paso, "imagen": imagen_de(receta, n) or plato})
    return etapas


class Assistant:
    def __init__(self, recipes):
        self.recipes = recipes
        self._cache = {}
        self.go_selection()

    # ---- lo que se muestra y se dice ----
    def _show(self, titulo, texto, hablado=None, imagen=None):
        self.titulo, self.texto = titulo, texto
        self._hablado, self.imagen = hablado, imagen

    @property
    def spoken(self):
        return self._hablado or to_spoken(self.texto)

    @property
    def etapas(self):
        if self.key not in self._cache:
            self._cache[self.key] = build_stages(self.recipes[self.key])
        return self._cache[self.key]

    def _show_step(self):
        receta = self.recipes[self.key]
        etapa = self.etapas[self.index]
        if self.index == 0:
            etiqueta = "Ingredientes"
        else:
            etiqueta = f"Paso {self.index} de {len(self.etapas) - 1}"
        self._show(f"{receta['nombre']} - {etiqueta}", etapa["texto"],
                   imagen=etapa["imagen"])

    # ---- transiciones ----
    def go_selection(self):
        self.state, self.key, self.index, self.paused = SELECCION, None, 0, False
        nombres = [r["nombre"] for r in self.recipes.values()]
        lista = "\n".join(f"{i}. {n}" for i, n in enumerate(nombres, 1))
        self._show("Seleccione receta", lista,
                   hablado="Seleccione receta. " + to_spoken(", ".join(nombres)))
        return "SPEAK"

    def _go_fin(self):
        self.state, self.paused = FIN, False
        receta = self.recipes[self.key]
        self._show("Fin de la receta", f"Fin de la receta de {receta['nombre']}.",
                   imagen=imagen_de(receta))
        return "SPEAK"

    def handle(self, cmd, arg=None):
        """cmd: SELECT, NEXT, PREV, REPEAT, PAUSE, RESUME.
        Devuelve "SPEAK" (leer self.spoken desde el principio), "STOP" (pausar
        la voz), "RESUME" (seguir por donde se quedó) o None."""
        if self.state == SELECCION:
            if cmd == "SELECT" and arg in self.recipes:
                self.key, self.state, self.index, self.paused = arg, LEYENDO, 0, False
                self._show_step()
                return "SPEAK"
            return None

        if self.state == LEYENDO:
            if cmd == "PAUSE":
                if self.paused:
                    return None
                self.paused = True
                return "STOP"
            if cmd == "RESUME":
                if not self.paused:
                    return None
                self.paused = False
                return "RESUME"  # seguir leyendo por donde se quedó
            if cmd == "PREV" and self.index == 0:
                return self.go_selection()  # volver a elegir receta
            if cmd == "NEXT" and self.index == len(self.etapas) - 1:
                return self._go_fin()
            if cmd in ("NEXT", "PREV", "REPEAT"):
                self.index += {"NEXT": 1, "PREV": -1}.get(cmd, 0)
                self.paused = False
                self._show_step()
                return "SPEAK"
            return None

        if self.state == FIN:
            if cmd == "NEXT":
                return self.go_selection()
            if cmd == "PREV":
                self.state, self.paused = LEYENDO, False
                self.index = len(self.etapas) - 1
                self._show_step()
                return "SPEAK"
        return None

from pathlib import Path

from asistente import EXTENSIONES, IMAGENES_DIR, imagen_de, load_recipes

try:
    from PIL import Image
except ImportError:  # sin Pillow no se puede verificar el contenido
    Image = None


def nombre_esperado(receta, numero=None):
    """Nombre que pide el JSON; si no dice nada, el de la convención."""
    rid = receta["id"]
    if numero is None:
        return receta.get("imagen") or f"{rid}.jpg"
    paso = receta["pasos"][numero - 1]
    explicito = paso.get("imagen") if isinstance(paso, dict) else None
    return explicito or f"{rid}_{numero}.jpg"


def estado_archivo(ruta):
    """Devuelve (texto, es_problema) sobre el contenido real del archivo."""
    if Image is None:
        return "", False
    try:
        with Image.open(ruta) as img:
            formato, (ancho, alto) = img.format, img.size
            img.verify()
    except Exception:
        return "ILEGIBLE: no es una imagen válida", True
    esperado = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}[ruta.suffix.lower()]
    if formato != esperado:
        return f"el contenido es {formato} y la extensión dice {ruta.suffix}", True
    return f"{ancho}x{alto}", False


def main():
    faltan = problemas = 0
    for r in load_recipes().values():
        rid = r["id"]
        print(f"\n{r['nombre']}   (carpeta imagenes\\{rid}\\)")
        casillas = [(nombre_esperado(r), imagen_de(r), "foto del plato")]
        for n, paso in enumerate(r["pasos"], 1):
            texto = paso["texto"] if isinstance(paso, dict) else paso
            casillas.append((nombre_esperado(r, n), imagen_de(r, n), texto))
        for nombre, ruta, desc in casillas:
            if ruta is None:
                faltan += 1
                print(f"  [FALTA  ] {nombre:34} {desc[:40]}")
                continue
            detalle, malo = estado_archivo(ruta)
            problemas += 1 if malo else 0
            aviso = ""
            if ruta.name.lower() != Path(nombre).name.lower():
                aviso = f"  (el JSON dice {nombre}; se usa {ruta.name})"
            print(f"  [{'REVISAR' if malo else 'OK':7}] {ruta.name:34} "
                  f"{detalle or desc[:40]}{aviso}")

        esperados = {rid} | {f"{rid}_{n}" for n in range(1, len(r["pasos"]) + 1)}
        esperados |= {Path(nombre).stem for nombre, _, _ in casillas}
        carpeta = IMAGENES_DIR / rid
        if carpeta.is_dir():
            for p in sorted(carpeta.iterdir()):
                if p.suffix.lower() not in EXTENSIONES or p.stem not in esperados:
                    print(f"  [NOMBRE INCORRECTO O SOBRANTE] {p.name}")
    print(f"\nFaltan: {faltan}   Con problemas: {problemas}")
    if Image is None:
        print("(Instala Pillow para comprobar también el contenido: uv pip install pillow)")


if __name__ == "__main__":
    main()
