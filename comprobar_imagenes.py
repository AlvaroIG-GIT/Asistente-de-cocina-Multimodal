"""Comprueba qué imágenes faltan, detecta nombres incorrectos y archivos que no
son una imagen válida."""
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