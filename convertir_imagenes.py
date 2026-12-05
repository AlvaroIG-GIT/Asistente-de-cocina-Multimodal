"""Convierte a JPG o PNG real las imágenes cuyo contenido no coincide con su
extensión (por ejemplo, un WEBP, un AVIF o un PNG guardado como .jpg).

Antes de tocar nada, guarda una copia del original en imagenes_originales/.
También corrige la orientación de las fotos de móvil y reduce las que superan
los 1600 píxeles de ancho.

Uso:
    python convertir_imagenes.py --prueba   # solo muestra qué haría
    python convertir_imagenes.py            # convierte
"""
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

BASE = Path(__file__).resolve().parent
IMAGENES = BASE / "imagenes"
COPIAS = BASE / "imagenes_originales"
FORMATO = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
ANCHO_MAX = 1600


def leer(ruta, esperado):
    """Devuelve (formato_real, imagen). La imagen es None si ya era correcta."""
    with Image.open(ruta) as img:
        formato = img.format
        if formato == esperado:
            return formato, None
        img.load()
        imagen = ImageOps.exif_transpose(img).copy()
    return formato, imagen


def preparar(imagen, esperado):
    """Reduce el tamaño si hace falta y deja el modo de color apto para guardar."""
    if imagen.width > ANCHO_MAX:
        alto = round(imagen.height * ANCHO_MAX / imagen.width)
        imagen = imagen.resize((ANCHO_MAX, alto), Image.LANCZOS)
    if esperado == "JPEG":
        if imagen.mode in ("RGBA", "LA", "P"):
            imagen = imagen.convert("RGBA")
            fondo = Image.new("RGB", imagen.size, "white")  # sin transparencia
            fondo.paste(imagen, mask=imagen.getchannel("A"))
            return fondo
        return imagen.convert("RGB")
    return imagen.convert("RGBA") if imagen.mode not in ("RGB", "RGBA") else imagen


def main():
    prueba = "--prueba" in sys.argv
    if not IMAGENES.is_dir():
        raise SystemExit(f"No existe la carpeta {IMAGENES}")
    convertidas = errores = correctas = 0
    for ruta in sorted(IMAGENES.rglob("*")):
        if not ruta.is_file() or ruta.suffix.lower() not in FORMATO:
            continue
        relativa = ruta.relative_to(IMAGENES)
        esperado = FORMATO[ruta.suffix.lower()]
        try:
            formato, imagen = leer(ruta, esperado)
        except Exception as e:
            errores += 1
            print(f"ERROR      {relativa}: no se puede abrir ({type(e).__name__}). "
                  "Ábrela a mano y vuelve a guardarla como JPG.")
            continue
        if imagen is None:
            correctas += 1
            continue
        if prueba:
            print(f"CONVERTIRÍA {relativa}: {formato} -> {esperado}")
            convertidas += 1
            continue
        copia = COPIAS / relativa
        copia.parent.mkdir(parents=True, exist_ok=True)
        if not copia.exists():
            shutil.copy2(ruta, copia)
        opciones = {"quality": 90, "optimize": True} if esperado == "JPEG" else {}
        preparar(imagen, esperado).save(ruta, esperado, **opciones)
        convertidas += 1
        print(f"CONVERTIDA {relativa}: {formato} -> {esperado}")
    verbo = "Se convertirían" if prueba else "Convertidas"
    print(f"\n{verbo}: {convertidas}   Ya correctas: {correctas}   Con error: {errores}")
    if convertidas and not prueba:
        print(f"Copias de los originales en {COPIAS.name}\\ (puedes borrarla cuando "
              "veas que todo está bien).")


if __name__ == "__main__":
    main()
