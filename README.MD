# Asistente de cocina manos libres (postres)

Proyecto de Sistemas Interactivos Inteligentes (Universidad Intercontinental de la Empresa). Un asistente que guía paso a paso por recetas de postres y se controla sin tocar nada: con gestos de la mano (cámara), con voz (micrófono) o con el teclado. Lee cada paso en voz alta y lo muestra en pantalla con una foto.

## Qué hace

- Muestra una carta con 6 recetas: flan, tarta de queso, tarta de la abuela, mousse de chocolate, natillas y bizcocho

- Al elegir una, enseña la lista de ingredientes en una libreta y después cada paso con su foto, y los lee en voz alta

- Se puede pausar, seguir por donde se quedó, repetir, avanzar, retroceder y salir al terminar

- La leyenda de la pantalla muestra siempre, para cada acción, todas sus formas de darla (gesto, tecla y palabra)

## Requisitos

- Windows 10/11 y Python 3.12 gestionado con uv

- Webcam y micrófono (opcionales: sin ellos funciona con teclado). Con auriculares con micrófono la voz funciona mejor

- Una voz en español de Windows (por ejemplo, Microsoft Helena)

- Ruta del proyecto sin caracteres especiales (sin «ñ» ni tildes): MediaPipe y Vosk fallan con ellas

## Instalación

    uv venv
    uv pip install -r requirements.txt


## Ejecución

    uv run python main.py                 gestos + voz + teclado
    uv run python main.py --sin-camara    sin cámara
    uv run python main.py --sin-voz       sin micrófono
    uv run python main.py --auriculares   escucha también mientras el asistente habla
    uv run python main.py --camara 1      otra cámara
    uv run python main.py --mic 2         otro micrófono


## Ejecución

 uv run python diagnostico_camara.py   # qué ve MediaPipe en tu mano
 uv run python diagnostico_voz.py      # micrófono, nivel y órdenes que entiende
 uv run python comprobar_imagenes.py   # imágenes que faltan o con formato incorrecto
 uv run python consola.py              # lógica sin ventana, con teclado


## Controles: cada acción de tres formas

| Acción | Gesto | Tecla | Palabra |
|---|---|---|---|
| Siguiente / empezar | 1 dedo | S o → | «siguiente» |
| Anterior | 2 dedos | A o ← | «anterior» |
| Repetir | pulgar | R | «repetir» |
| Pausa | palma abierta | P | «pausa» o «pausar» |
| Seguir | palma abierta | K | «seguir» |
| Elegir receta | apuntar con 1 dedo, o 2 manos con su número | 1 a 6 | su nombre |
| Salir (al terminar) | palma 1,5 s | Esc | «salir» |

F11 alterna pantalla completa. La leyenda inferior muestra siempre todas las entradas.

## Estructura del repositorio

| Archivo | Qué hace |
|---|---|
| `main.py` | 	Programa principal: une cámara, voz, teclado, lógica y pantalla |
| `asistente.py` | 	Máquina de estados (selección, lectura, fin) y carga de recetas |
| `recetas.json` | 	Las 6 recetas: ingredientes y pasos |
| `interfaz.py` | Pantallas con Pygame |
| `gestos.py` | Cámara, MediaPipe y reglas de gestos |
| `voz.py` | Voz de entrada con Vosk |
| `habla.py` | 	Voz de salida con pausa y reanudación |
| `imagenes/` | Foto de cada plato y de cada paso |
| `comprobar_imagenes.py`, `convertir_imagenes.py` | Herramientas de imágenes |
| `diagnostico_camara.py`, `diagnostico_voz.py`, `consola.py` | Comprobaciones de cámara y micrófono |
| `docs/diagramas` | Diagramas de diseño e informe técnico

## Decisiones de diseño

- **Una sola fuente de verdad:** el texto de cada paso sale de `recetas.json` y se usa tanto en pantalla como en la voz, para que nunca se contradigan

- **Tres canales con las mismas órdenes:**gestos, voz y teclado producen las mismas órdenes y las decide un único componente, así que no se contradicen

- **Gestos fiables:** voto sobre 7 fotogramas, tiempo de permanencia (0,8 s; 0,5 s la pausa; 1,5 s salir), disparo único y bloqueo al cambiar de pantalla

- **Voz sin eco:** vocabulario cerrado por pantalla; mientras el asistente habla solo se escucha «pausa»

- **Cámara y voz en hilos aparte**, para que la ventana vaya fluida; si fallan, la aplicación sigue con el teclado

- **Obstáculos:** rutas con «ñ» rompían MediaPipe; pygame.font.SysFont falla en algunos Windows (se cargan las fuentes directamente); las imágenes descargadas venían con un formato distinto al de su extensión (hay un conversor); los micrófonos integrados no admiten siempre 16 kHz mono (se prueban varias configuraciones)

## Diario de desarrollo

Las fechas son las del trabajo real. El repositorio se organizó en commits por partes el 03/12/2026.

| Fecha | Trabajo |
|---|---|
| dd/mm/2026 | Diseño: diagramas e informe |
| 16/11/2026 | Estructura inicial, estados y primera lógica por consola |
| 26/11/2026 | Recetas completas, voz de salida con pausa, imágenes y herramientas |
| 27/11/2026 | Interfaz con Pygame |
| 28/11/2026 | Cámara y gestos con MediaPipe |
| 01/12/2026 | Salir con la palma al terminar la receta |
| 02–03/12/2026 | Voz de entrada con Vosk y leyenda con todas las entradas |