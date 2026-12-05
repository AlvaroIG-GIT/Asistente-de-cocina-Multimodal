# Informe técnico: asistente de cocina manos libres para repostería

| | |
|---|---|
| **Asignatura** | Sistemas Interactivos Inteligentes, Universidad Intercontinental de la Empresa (UIE) |
| **Autor** | [Nombre y apellidos] |
| **Fecha** | Diciembre de 2026 |
| **Plataforma** | Windows 10/11, Python 3.12 (gestionado con uv) |
| **Tecnologías** | Pygame, MediaPipe, OpenCV, Vosk, pyttsx3, Pillow, NumPy, sounddevice |

## Índice

1. [Resumen y objetivo](#1-resumen-y-objetivo)
2. [Descripción técnica del sistema](#2-descripción-técnica-del-sistema)
3. [Datos de entrada](#3-datos-de-entrada)
4. [Datos de salida](#4-datos-de-salida)
5. [Descripción de cada fichero y biblioteca](#5-descripción-de-cada-fichero-y-biblioteca)
6. [Pruebas y resultados observados](#6-pruebas-y-resultados-observados)
7. [Mejoras futuras](#7-mejoras-futuras)
8. [Conclusiones](#8-conclusiones)

---

## 1. Resumen y objetivo

Al hacer repostería las manos suelen estar manchadas (harina, masa, huevo) y el entorno es ruidoso (batidora, extractor). Tocar una pantalla, pasar las páginas de un libro o escribir en un teclado interrumpe el trabajo y ensucia el dispositivo.

Este proyecto es un **asistente de cocina manos libres**: un programa de escritorio que guía al usuario paso a paso por seis recetas de postres (flan, tarta de queso, tarta de la abuela, mousse de chocolate, natillas y bizcocho). Muestra cada paso en pantalla con una foto, lo lee en voz alta y se controla **sin tocar nada**, por tres canales equivalentes:

- **Gestos de la mano**, captados por la cámara.
- **Voz**, captada por el micrófono (palabras clave en español).
- **Teclado** (siempre disponible, como respaldo y para desarrollo).

El objetivo técnico es construir un **sistema multimodal** donde cada canal aporta lo que el otro no puede: los gestos funcionan con ruido, la voz funciona cuando las manos están ocupadas o fuera del campo de la cámara, y el teclado funciona siempre. Los tres producen **las mismas órdenes** y las ejecuta un único componente, de modo que nunca se contradicen.

---

## 2. Descripción técnica del sistema

### 2.1 Alcance: qué se implementó y qué no

| Elemento | Estado | Observación |
|---|---|---|
| Carta de 6 recetas con foto, selección por voz, gesto, teclado o ratón | Implementado | |
| Lista de ingredientes como libreta de apuntes | Implementado | Se genera desde `recetas.json` |
| Un paso por pantalla con foto y texto grande | Implementado | Una foto por paso, con la del plato como respaldo |
| Lectura en voz alta con pausa y reanudación por donde se quedó | Implementado | Voz de Windows (Microsoft Helena, es-ES) |
| Órdenes: siguiente, anterior, repetir, pausa, seguir, salir | Implementado | Por gestos, voz y teclado |
| Pantalla final con opciones de otra receta, último paso y salir | Implementado | |
| Temporizadores de horneado | **No implementado** | Previsto en el borrador inicial |
| Consultas de cantidades y conversiones de unidades | **No implementado** | Previsto en el borrador inicial |
| Reconocimiento visual de ingredientes y utensilios | **No implementado** | MediaPipe Hands no reconoce objetos; era un proyecto aparte |
| Gesto de «deslizar» la mano | Sustituido | Se usan posturas estáticas con tiempo de permanencia, más fiables |
| Cambio automático de canal según el ruido ambiente | **No implementado** | Los canales están siempre activos en paralelo; ver apartado 3.5 |
| Evaluación con usuarios (3 participantes) | Pendiente | Ver apartados 6 y 7 |

### 2.2 Arquitectura

```mermaid
flowchart LR
    subgraph Entradas
        C["Cámara"] --> G["gestos.py: MediaPipe y reglas"]
        M["Micrófono"] --> V["voz.py: Vosk"]
        K["Teclado y ratón"] --> MAIN
    end
    G --> MAIN["main.py: bucle principal"]
    V --> MAIN
    MAIN --> A["asistente.py: máquina de estados"]
    R[("recetas.json")] --> A
    I[("imagenes")] --> A
    A --> MAIN
    MAIN --> UI["interfaz.py: pantalla Pygame"]
    MAIN --> H["habla.py: voz de salida"]
```

Idea central: **todas las entradas se convierten en las mismas órdenes** (`SELECT`, `NEXT`, `PREV`, `REPEAT`, `PAUSE`, `RESUME`) y solo `asistente.py` las interpreta. Quien produce la orden (gesto, voz o tecla) es irrelevante para la lógica, y por eso no pueden darse órdenes contradictorias. La interfaz y la voz de salida **no deciden nada**: solo reproducen el estado que les entrega el asistente.

**Una sola fuente de verdad para lo que se ve y se oye:** el texto de cada paso sale de `recetas.json` y se usa tanto en pantalla como en la voz. Solo hay tres diferencias deliberadas (apartado 4.3).

### 2.3 Máquina de estados

```mermaid
stateDiagram-v2
    [*] --> SELECCION
    SELECCION --> LEYENDO: elegir receta
    LEYENDO --> LEYENDO: siguiente, anterior, repetir, pausa, seguir
    LEYENDO --> SELECCION: anterior en los ingredientes
    LEYENDO --> FIN: siguiente en el último paso
    FIN --> SELECCION: siguiente / otra receta
    FIN --> LEYENDO: anterior
    FIN --> [*]: salir
    SELECCION --> [*]: Esc o cerrar ventana
```

| Estado | Qué ocurre | Subestados |
|---|---|---|
| `SELECCION` | Muestra la carta de recetas y lee sus nombres | |
| `LEYENDO` | Muestra y lee la receta elegida | **Ingredientes** (etapa 0), **Pasos** (etapas 1 a N) y **Pausa** (indicador, no es un estado aparte) |
| `FIN` | «Fin de la receta» con las opciones finales | |

La **pausa** es un indicador dentro de `LEYENDO`: corta la voz, mantiene el texto en pantalla y se cancela con «seguir» o con cualquier orden de navegación.

### 2.4 Ejecución e hilos

| Hilo / proceso | Qué hace | Cómo se comunica |
|---|---|---|
| **Principal** (Pygame, hasta 60 FPS) | Lee eventos de teclado y ratón, recoge lo que dicen los otros hilos, actualiza la máquina de estados y dibuja | |
| **Cámara** (`gestos.Camara`) | Lee la cámara, ejecuta MediaPipe, vota la postura y guarda el último resultado | Un resultado compartido protegido con un cerrojo |
| **Escucha** (`voz.Escucha`) | Capta audio en bloques de 250 ms y lo pasa a Vosk | Una cola de órdenes reconocidas |
| **Voz de salida** (`habla.Speaker`) | Cada lectura es un **proceso aparte** de Python con pyttsx3 | Se le envía el texto por la entrada estándar; devuelve la posición de cada palabra por la salida estándar |

Cámara, micrófono y voz de salida son independientes: si cualquiera falla (cámara ocupada, sin micrófono, sin modelo de voz), el programa avisa por la terminal y **sigue con los canales que quedan**.

### 2.5 Requisitos

- **Hardware:** ordenador con Windows, webcam, micrófono (con auriculares con micrófono funciona mejor, ver apartado 6) y altavoces.
- **Software:** Python 3.12, bibliotecas de `requirements.txt`, una voz de Windows en español (Microsoft Helena) y el modelo `vosk-model-small-es-0.42` (39 MB, no incluido en el repositorio).
- **Sin internet:** todo el procesamiento es local. La cámara y el micrófono no se envían ni se guardan en ningún sitio.
- **Ruta del proyecto sin caracteres especiales:** MediaPipe y Vosk (código en C++) fallan con rutas que contienen letras como la «ñ».

### 2.6 Decisiones de diseño y su justificación

| Decisión | Motivo |
|---|---|
| **Tres canales equivalentes en lugar de uno** | Ningún canal sirve en todas las condiciones de una cocina: con ruido la voz falla, con las manos ocupadas los gestos fallan, y con las manos sucias el teclado no es una opción |
| **Gestos para las órdenes principales** | En una cocina hay ruido (batidora, extractor, hornos) y un micrófono lejano lo capta mal; la cámara no se ve afectada por el ruido |
| **Voz con vocabulario cerrado por pantalla** | Se reconocen pocas palabras posibles en cada momento, lo que aumenta mucho la precisión y reduce las órdenes falsas |
| **Posturas estáticas con tiempo de permanencia** | Evita que un movimiento cualquiera cuente como orden (problema del «Midas touch») |
| **Pantalla grande, alto contraste y foto por paso** | Se mira de pie y a cierta distancia, con las manos ocupadas |
| **Procesamiento local (Vosk, MediaPipe, pyttsx3)** | Privacidad, sin conexión y sin coste |
| **Un solo componente decide el estado** | Elimina contradicciones entre canales y simplifica las pruebas |
| **Lectura y pantalla desde el mismo texto** | Lo que se oye nunca difiere de lo que se lee |

---

## 3. Datos de entrada

### 3.1 Voz

**Cómo funciona.** El audio se capta a 16 kHz, mono, en bloques de 250 ms. **Vosk** (modelo pequeño de español) reconoce el audio restringido a una **lista cerrada de frases** que cambia con la pantalla. Solo se aceptan resultados con una **seguridad igual o superior a 0,6**.

**Dos modos:**

| Modo | Cuándo | Qué se escucha mientras el asistente habla |
|---|---|---|
| **Seguro** (por defecto) | Altavoces y micrófono sin auriculares | Solo «pausa», «pausar» o «espera» (palabras que no aparecen en las recetas), para que el asistente no se obedezca a sí mismo |
| **Auriculares** (`--auriculares`) | El micrófono no capta el altavoz | Todas las órdenes de la pantalla actual |

Además, al terminar de hablar el asistente se **ignora el micrófono 600 ms** (cola del eco).

#### 3.1.1 Fase: selección de receta

| Frase | Orden | Resultado |
|---|---|---|
| «flan» | `SELECT` | Elige el flan |
| «tarta de queso», «queso» | `SELECT` | Elige la tarta de queso |
| «tarta de la abuela», «abuela» | `SELECT` | Elige la tarta de la abuela |
| «mousse de chocolate», «mus de chocolate», «chocolate» | `SELECT` | Elige la mousse de chocolate |
| «natillas» | `SELECT` | Elige las natillas |
| «bizcocho» | `SELECT` | Elige el bizcocho |
| Cualquier otra palabra | (ninguna) | Ignorada |

Mientras el asistente lee la lista de recetas **no se escucha nada** (diría los propios nombres); empieza a escuchar 600 ms después de terminar. Con `--auriculares` se escucha también durante la lectura.

#### 3.1.2 Fase: receta (ingredientes, pasos y pausa)

| Frases | Orden | Resultado en los ingredientes | Resultado en un paso |
|---|---|---|---|
| «siguiente», «siguiente paso», «adelante», «empezar» | `NEXT` | Pasa al paso 1 | Pasa al paso siguiente; en el último paso, va al final |
| «anterior», «paso anterior», «atrás» | `PREV` | Vuelve a la selección de receta | Vuelve al paso anterior (desde el paso 1, a los ingredientes) |
| «repetir», «otra vez» | `REPEAT` | Vuelve a leer los ingredientes | Vuelve a leer el paso desde el principio |
| «pausa», «pausar», «espera» | `PAUSE` | Corta la voz; el texto sigue en pantalla y aparece «PAUSA» | Igual |
| «seguir», «sigue», «continúa» | `RESUME` | Solo si estaba en pausa: continúa por donde iba | Igual |

Con el asistente hablando (modo seguro) solo se atienden «pausa», «pausar» y «espera». La respuesta a «pausa» usa el **resultado parcial** de Vosk, sin esperar a que termine la frase, para cortar rápido. Una vez en pausa el asistente calla y ya se aceptan todas las órdenes de la tabla.

#### 3.1.3 Fase: final de la receta

| Frases | Orden | Resultado |
|---|---|---|
| «siguiente», «otra receta» | `NEXT` | Vuelve a la selección de receta |
| «anterior», «paso anterior», «atrás» | `PREV` | Vuelve al último paso |
| «salir», «cerrar» | `EXIT` | Cierra el programa |
| «repetir», «pausa» | (ninguna) | No están en el vocabulario de esta pantalla: se ignoran |

#### 3.1.4 Limitaciones de la voz

| Limitación | Detalle y mitigación |
|---|---|
| **Ruido ambiente** | Es el punto débil de la voz en una cocina. Mitigación: los gestos y el teclado siguen disponibles; con auriculares con micrófono se reduce mucho |
| **Eco del propio asistente** | El micrófono capta el altavoz. Mitigación: vocabulario cerrado, modo seguro, cola de 600 ms y umbral de seguridad |
| **Calidad del micrófono** | En las pruebas, el micrófono integrado del portátil no captó voz en la configuración por defecto, y unos auriculares con micrófono sí (apartado 6) |
| **Latencia** | Bloques de 250 ms más el tiempo que Vosk tarda en dar por terminada la frase (estimado entre 0,5 y 1 s tras decir la palabra; no medido). «Pausa» responde antes por el resultado parcial |
| **Vocabulario cerrado** | Solo se entienden las frases de la tabla; no hay conversación libre |
| **Idioma y acento** | Español, modelo pequeño: menos preciso que los grandes. Palabras fuera de su léxico (como «mousse») se cubren con alias («mus de chocolate», «chocolate») |
| **Una persona** | Si hablan varias personas a la vez, el reconocimiento empeora |
| **Distancia al micrófono** | No evaluada formalmente; con micrófono de auricular está a pocos centímetros de la boca |

### 3.2 Gestos

**Cómo funciona.** Una webcam (640×480 solicitados) alimenta **MediaPipe Hands**, que da 21 puntos por mano. Un dedo se considera **extendido** si su punta está más lejos de la muñeca que su articulación intermedia; se usan **distancias y no coordenadas verticales**, así que funciona con la mano algo inclinada y es igual para mano izquierda o derecha. La imagen se voltea como un espejo.

**Posturas reconocidas (una mano):**

| Postura | Dedos | Nota |
|---|---|---|
| **INDICE** | Solo el índice | El pulgar se ignora (es el dedo que peor se detecta) |
| **DOS** | Índice y corazón | El pulgar se ignora |
| **PULGAR** | Solo el pulgar | |
| **PALMA** | Índice, corazón, anular y meñique | El pulgar se ignora |

Con **dos manos** a la vez, la suma de dedos extendidos de ambas es un **número** (0 a 10); solo valen del 1 al 6.

**Cómo se evitan los gestos accidentales (cuatro capas):**

1. **Votación:** un gesto solo se acepta si aparece en al menos 5 de los últimos 7 fotogramas.
2. **Tiempo de permanencia:** hay que mantenerlo un tiempo antes de ejecutarlo (ver apartado 3.6).
3. **Disparo único:** no se repite hasta soltar el gesto o cambiar a otro.
4. **Bloqueo tras cambiar de pantalla:** el gesto que se mantiene al cambiar de fase no cuenta hasta que se suelte (así el dedo con el que se elige una receta no pasa solo al primer paso).

#### 3.2.1 Fase: selección de receta

| Gesto | Resultado | Tiempo |
|---|---|---|
| Una mano, solo el índice (INDICE) | Aparece un cursor que sigue a la punta del dedo | Aparece al estabilizarse el gesto (~0,2 s) |
| Mantener el cursor sobre una tarjeta | La elige; se llena una barra de progreso | 1500 ms |
| Dos manos con N dedos en total (N de 1 a 6) | Elige la receta N | 1000 ms |
| Dos manos con 0 o más de 6 dedos | Sin efecto | |
| PALMA, PULGAR, DOS | Sin efecto | |

El cursor solo empieza a contar cuando el dedo **sale de las tarjetas o se mueve más de 40 píxeles**, para no elegir nada solo porque el dedo ya estuviera encima al aparecer el menú. Se usa solo la zona central de la imagen de la cámara (70 % de ancho y 76 % de alto) para alcanzar los bordes sin estirar el brazo, y la posición se suaviza (media móvil exponencial, factor 0,35).

#### 3.2.2 Fase: receta (ingredientes, pasos y pausa)

| Gesto | Orden | Resultado en los ingredientes | Resultado en un paso | Tiempo |
|---|---|---|---|---|
| 1 dedo (INDICE) | `NEXT` | Pasa al paso 1 | Siguiente paso; en el último, va al final | 800 ms |
| 2 dedos (DOS) | `PREV` | Vuelve a la selección | Paso anterior | 800 ms |
| Pulgar (PULGAR) | `REPEAT` | Relee los ingredientes | Relee el paso | 800 ms |
| Palma (PALMA) | `PAUSE` | Pausa la voz | Pausa la voz | 500 ms |
| Palma, estando en pausa | `RESUME` | Continúa por donde iba | Continúa por donde iba | 500 ms |
| Dos manos | (ninguna) | Sin efecto | Sin efecto | |

La palma **alterna** pausa y seguir. La pausa es más rápida (500 ms) por ser una orden urgente.

#### 3.2.3 Fase: final de la receta

| Gesto | Orden | Resultado | Tiempo |
|---|---|---|---|
| 1 dedo | `NEXT` | Vuelve a la selección de receta | 800 ms |
| 2 dedos | `PREV` | Vuelve al último paso | 800 ms |
| Palma | `EXIT` | **Cierra el programa** (como Esc) | **1500 ms** |
| Pulgar | (ninguna) | Se ignora del todo (ni siquiera muestra barra) | |

Cerrar el programa no se puede deshacer, por eso exige más tiempo que cualquier otro gesto.

#### 3.2.4 Limitaciones de los gestos

| Limitación | Detalle y mitigación |
|---|---|
| **Luz** | Poca luz o contraluz empeoran la detección. Mitigación: la voz y el teclado siguen funcionando |
| **Distancia a la cámara** | La mano debe verse entera y con tamaño suficiente; se recomienda unos 40 a 60 cm (valor orientativo, no medido). Más lejos los dedos se distinguen peor |
| **Orientación de la mano** | Hay que mostrar la mano **vertical, con la palma hacia la cámara y los dedos hacia arriba**. Si se señala hacia la cámara, el dedo se ve «de frente», parece corto y no se reconoce |
| **El pulgar** | Es el dedo menos fiable. Por eso solo se usa en el gesto «repetir» y se ignora en el resto |
| **Latencia deliberada** | El tiempo de permanencia añade 0,5 a 1,5 s por orden; es el precio de evitar falsas órdenes |
| **Fatiga** | Mantener el brazo levantado cansa en sesiones largas |
| **Manos ocupadas** | Si sostienes un recipiente, no puedes hacer el gesto; es el caso en el que sirve la voz |
| **Máximo de dos manos** | El detector está limitado a dos manos; manos de otras personas pueden interferir |
| **Fotogramas por segundo** | Depende de la cámara y el ordenador (en torno a 30). Con menos, la votación y el cursor tardan más |

### 3.3 Teclado

El teclado está **siempre activo** y no tiene tiempo de permanencia ni votación: la orden se ejecuta en el mismo fotograma (≤ 16 ms a 60 FPS). Sirve de respaldo y para desarrollo.

| Tecla | Selección | Ingredientes | Paso | Final |
|---|---|---|---|---|
| **1 a 6** | Elige la receta N | Sin efecto | Sin efecto | Sin efecto |
| **7 a 9** | Sin efecto | Sin efecto | Sin efecto | Sin efecto |
| **S** o **→** | Sin efecto | Pasa al paso 1 | Siguiente paso (en el último, final) | Selección |
| **A** o **←** | Sin efecto | Vuelve a la selección | Paso anterior | Último paso |
| **R** | Sin efecto | Relee los ingredientes | Relee el paso | Sin efecto |
| **P** | Sin efecto | Pausa | Pausa | Sin efecto |
| **K** | Sin efecto | Sigue (solo en pausa) | Sigue (solo en pausa) | Sin efecto |
| **F11** | Pantalla completa (igual en todas las fases) | Igual | Igual | Igual |
| **Esc** | Sale del programa (igual en todas las fases) | Igual | Igual | Igual |

**Limitación:** exige tocar el ordenador, que es justo lo que el sistema quiere evitar; por eso es solo el canal de respaldo.

### 3.4 Otros datos de entrada

| Dato | Para qué sirve | Resultado |
|---|---|---|
| **Clic del ratón** sobre una tarjeta (selección) | Elegir receta | Elige la receta al instante |
| **Posición del ratón** (si no hay cámara o falla) | Sustituye al dedo como cursor | Misma permanencia de 1500 ms sobre una tarjeta |
| **Cerrar la ventana** | Salir | Cierra el programa |
| **Cambiar el tamaño de la ventana** | Adaptar la pantalla | Todas las medidas son relativas, así que se reorganiza |
| **Argumentos de la línea de comandos** | Configurar el arranque | `--sin-camara`, `--sin-voz`, `--auriculares`, `--camara N`, `--mic N` |
| **`recetas.json`** | Datos de las recetas | Nombre, alias de voz, ingredientes y pasos |
| **Carpeta `imagenes/`** | Fotos del plato y de cada paso | Se asignan por convención de nombres |
| **Modelo de Vosk** | Reconocimiento de voz | Carpeta `vosk-model-small-es-0.42` junto a `main.py` |
| **Fuentes de Windows** | Tipografía | Segoe UI y Ink Free (letra manuscrita de la libreta) |

### 3.5 Fusión de canales y resolución de conflictos

| Situación | Cómo se resuelve |
|---|---|
| Voz y gesto dan órdenes a la vez | Las dos pasan por el mismo componente; tras una orden, **la voz no admite otra durante 700 ms**, y el gesto que se mantiene se bloquea hasta soltarse |
| El asistente se oye a sí mismo | Vocabulario cerrado, modo seguro, cola de eco de 600 ms y umbral de seguridad 0,6 |
| Dos órdenes contradictorias | Imposible por diseño: solo la máquina de estados decide, y cada orden se aplica en secuencia |
| Una orden no válida en la fase actual | Se ignora (por ejemplo, «repetir» en la selección) |
| Falla un canal (sin cámara, sin micrófono) | El programa lo avisa por la terminal y sigue con los demás; la leyenda deja de mostrar ese canal |
| Ruido ambiente alto | **No se detecta automáticamente.** Los canales siempre están activos y el usuario elige con cuál dar cada orden |

### 3.6 Tiempos, distancias y otros parámetros de las entradas

Los valores marcados como **fijados** están definidos en el código; los marcados como **estimados** salen de esos parámetros y no se midieron con instrumentos.

| Parámetro | Valor | Tipo |
|---|---|---|
| Votación de gestos | 5 de 7 fotogramas | Fijado |
| Retraso por votación (a ~30 FPS) | ~170 a 230 ms | Estimado |
| Permanencia: siguiente, anterior, repetir | 800 ms | Fijado |
| Permanencia: pausa y seguir | 500 ms | Fijado |
| Permanencia: salir | 1500 ms | Fijado |
| Permanencia: elegir por número (2 manos) | 1000 ms | Fijado |
| Permanencia: elegir apuntando a una tarjeta | 1500 ms | Fijado |
| **Latencia total de un gesto «siguiente»** | **~1,0 a 1,1 s** | Estimado |
| **Latencia total de «pausa» con gesto** | **~0,7 s** | Estimado |
| **Latencia total de «salir» con gesto** | **~1,7 s** | Estimado |
| Movimiento mínimo del dedo para activar el menú | 40 píxeles | Fijado |
| Suavizado del cursor | 0,35 (media móvil exponencial) | Fijado |
| Zona útil de la imagen de cámara | 70 % × 76 % centrales | Fijado |
| Resolución de cámara solicitada | 640 × 480 | Fijado |
| Detección de manos | confianza mínima 0,7; seguimiento 0,6; máx. 2 manos | Fijado |
| Distancia mano-cámara recomendada | 40 a 60 cm | Orientativo (no medido) |
| Bloque de audio | 250 ms (4000 muestras a 16 kHz) | Fijado |
| Seguridad mínima del reconocimiento de voz | 0,6 | Fijado |
| Ignorar el micrófono tras hablar el asistente | 600 ms | Fijado |
| Bloqueo de la voz entre órdenes | 700 ms | Fijado |
| Latencia de una orden por voz | ~0,5 a 1 s tras decir la palabra | Estimado |
| Latencia del teclado | ≤ 16 ms | Estimado (60 FPS) |
| Ganancia del micrófono | 1,0 (ajustable en `voz.py`) | Fijado |

### 3.7 Limitaciones multimodales a tener en cuenta

| Aspecto | Consideración |
|---|---|
| **Complementariedad** | Gestos: ruido, manos libres a distancia. Voz: manos ocupadas, cámara sin ver al usuario. Teclado: siempre, pero exige contacto |
| **Latencias distintas** | Los gestos son más lentos (permanencia) y la voz depende del reconocedor; el teclado es inmediato. El usuario puede elegir el canal más cómodo en cada momento |
| **Retroalimentación** | La pantalla muestra siempre qué ve cada canal: el gesto detectado con su barra de progreso, la miniatura de la cámara con los puntos de la mano y lo que ha oído la voz |
| **Descubribilidad** | La leyenda inferior lista, para cada acción, **todas sus formas de darla** (gesto, tecla y palabra) y cambia con la fase |
| **Prevención de errores** | Votación, permanencia, disparo único, umbral de voz, vocabulario cerrado, bloqueo entre órdenes y más tiempo para la orden destructiva (salir) |
| **Privacidad** | Todo se procesa en local; no se guarda ni envía audio ni vídeo |
| **Accesibilidad** | Alto contraste, texto grande y tres vías de entrada. No se ha evaluado con personas con discapacidad |
| **Entorno** | Iluminación, ruido, distancia y encuadre influyen y no están controlados |

---

## 4. Datos de salida

El sistema genera tres tipos de salida: **imágenes**, **texto** y **voz**. La pantalla es una ventana de 1280×720 (redimensionable, con pantalla completa en F11) y todas sus medidas son relativas.

### 4.1 Imágenes

| Fase | Qué se muestra |
|---|---|
| **Selección** | Seis tarjetas con la **foto del plato** de cada receta |
| **Ingredientes** | La **foto del plato**, enmarcada como una fotografía junto a la libreta |
| **Paso** | La **foto específica del paso** (por ejemplo, «batir los huevos»). Si falta, se usa la del plato |
| **Pausa** | La misma foto del paso |
| **Final** | La **foto del plato** |
| **Siempre (con cámara)** | Una **miniatura de la cámara** con los puntos de la mano dibujados, para saber que el sistema la ve |

**Cómo se asignan:** por convención de nombres, `imagenes/<receta>/<receta>.jpg` para el plato y `imagenes/<receta>/<receta>_<n>.jpg` para el paso `n`. Hay 6 platos y 45 pasos (51 imágenes).

**Limitaciones de las imágenes:**

- Se admiten JPG y PNG; las fotos descargadas de internet venían a veces en WEBP, AVIF o PNG con extensión `.jpg`, y una herramienta las convierte.
- Se muestran **enteras, sin recortar**, centradas en su marco (las verticales dejan bandas laterales).
- Las imágenes de baja resolución (por ejemplo, iconos de 512×512) se amplían y se ven algo borrosas.
- Si una imagen no se puede cargar se dibuja un hueco gris con «Sin imagen», sin interrumpir el programa.

### 4.2 Texto

| Fase | Texto en pantalla |
|---|---|
| **Selección** | Título «Seleccione receta»; en cada tarjeta, el **nombre** y el **número** (1 a 6); barra de progreso en la tarjeta que se está eligiendo |
| **Ingredientes** | Título «Receta - Ingredientes»; la lista de ingredientes como **libreta** (renglones, margen rojo, letra manuscrita); el nombre de la receta bajo la foto |
| **Paso** | Título «Receta - Paso n de N»; una **barra de progreso** de la receta; el **texto del paso** con la letra más grande que quepa; etiqueta «PAUSA» si está en pausa |
| **Final** | «Fin de la receta de X.» en grande, y un aviso con **todas las formas de salir** (gesto, tecla y palabra) |
| **Siempre (franja inferior)** | La **leyenda** con todas las entradas de cada acción; el **gesto detectado** con su barra de progreso; el **estado de la voz** («te escucho», «he oído …», «espera a que termine de leer») |

**Leyenda de ejemplo** (en un paso): `Siguiente (1 dedo / tecla S / decir «siguiente»)`, `Anterior (2 dedos / tecla A / decir «anterior»)`, `Repetir (pulgar / tecla R / decir «repetir»)` y `Pausa (palma / tecla P / decir «pausa»)`. Solo se muestran las entradas disponibles: sin cámara no aparecen los gestos y sin micrófono no aparecen las palabras.

**Limitaciones del texto:**

- Los números van siempre en **dígitos** (35 minutos, no «treinta y cinco»).
- El texto del paso se reduce automáticamente si es largo, hasta un mínimo de 20 píxeles de alto; una receta con pasos muy largos quedaría pequeña.
- La leyenda inferior usa letra pequeña; se pensó para consultarla de cerca, no a distancia.
- No se ha evaluado la legibilidad a distancia ni con daltonismo.

### 4.3 Voz de salida

La voz es la de Windows en español (**Microsoft Helena**), a **130 palabras por minuto** (más lenta que lo normal, para seguirla trabajando).

| Fase | Qué dice |
|---|---|
| **Selección** | «Seleccione receta. Flan, Tarta de queso, Tarta de la abuela, Mus de chocolate, Natillas, Bizcocho.» |
| **Ingredientes** | «<Receta>. Ingredientes: a, b y c.» (los ingredientes se unen con comas y una «y» final) |
| **Paso** | El texto del paso |
| **Pausa** | Se calla de inmediato |
| **Seguir** | Continúa **por donde iba**, repitiendo la última palabra para que no suene cortado |
| **Repetir** | Vuelve a leer el paso desde el principio |
| **Final** | «Fin de la receta de X.» |

**Diferencias entre lo que se lee y lo que se dice (las únicas tres):**

1. En la lista de recetas, la pantalla lleva números (1 a 6) y la voz solo dice los nombres.
2. «mousse» se dice «mus», porque el sintetizador lo pronuncia mal.
3. El número «1» se dice «un» o «una» según corresponda («1 litro» suena «un litro»; «1 cucharada», «una cucharada»).

**Limitaciones de la voz de salida:**

| Limitación | Detalle |
|---|---|
| **Voz robótica** | Es una voz sintética de Windows, no neuronal; se entiende bien pero suena artificial |
| **Depende de Windows** | Necesita una voz en español instalada (Helena); sin ella suena una voz inglesa |
| **Retraso al empezar** | Cada lectura arranca un proceso aparte, lo que añade un pequeño retraso (estimado en torno a medio segundo; no medido) |
| **Pausa** | Corta de inmediato, incluso a mitad de palabra |
| **Reanudación** | Vuelve a empezar una palabra antes; no recupera el punto exacto del sonido |
| **Velocidad** | Fija en 130 palabras por minuto; no hay ajuste en la interfaz |
| **Solapamiento** | Una orden nueva corta lo que se estaba leyendo |

### 4.4 Otras salidas

| Salida | Qué es |
|---|---|
| **Cursor** | Un círculo que sigue al dedo (o al ratón si no hay cámara); el del sistema se oculta |
| **Barra de progreso de gestos** | Muestra cuánto falta para que el gesto se confirme |
| **Miniatura de la cámara** | Se ve a la derecha, con los puntos de la mano |
| **Terminal** | Avisos de fallos (cámara no disponible, falta el modelo de voz, micrófono no disponible) |

### 4.5 Parámetros de las salidas

| Parámetro | Valor |
|---|---|
| Ventana | 1280×720, redimensionable; F11 pantalla completa |
| Fotogramas por segundo | máximo 60 (~16,7 ms por fotograma) |
| Velocidad de la voz | 130 palabras por minuto |
| Tamaño mínimo del texto de un paso | 20 píxeles |
| Cuadrícula de recetas | 3 columnas × 2 filas |
| Miniatura de la cámara | 320 píxeles de ancho enviados; se escala en pantalla |
| Caché de imágenes | Cada foto se reescala una vez por tamaño y se guarda en memoria |

---

## 5. Descripción de cada fichero y biblioteca

### 5.1 Visión general

| Fichero | Papel |
|---|---|
| `main.py` | Programa principal: une todo |
| `asistente.py` | Lógica: máquina de estados y carga de recetas |
| `recetas.json` | Datos de las 6 recetas |
| `gestos.py` | Cámara, MediaPipe y reglas de gestos |
| `voz.py` | Voz de entrada (Vosk) |
| `habla.py` | Voz de salida con pausa y reanudación |
| `interfaz.py` | Pantallas (Pygame) |
| `consola.py` | Prueba de la lógica por teclado, sin ventana |
| `diagnostico_camara.py` | Comprueba qué ve MediaPipe |
| `diagnostico_voz.py` | Comprueba el micrófono y el reconocimiento |
| `comprobar_imagenes.py` | Revisa que estén todas las imágenes |
| `convertir_imagenes.py` | Arregla imágenes en formato incorrecto |
| `requirements.txt` | Dependencias con versiones |
| `imagenes/` | Fotos de platos y pasos |
| `docs/diagramas` | Diagramas de diseño |

### 5.2 `main.py`: programa principal

**Bibliotecas:** `pygame`, `sys`, `time`, `types`.

**Función:** abre la ventana, arranca la cámara y la escucha, y en cada fotograma recoge eventos, convierte las órdenes en cambios de estado, y dibuja.

| Elemento | Qué hace |
|---|---|
| `TECLAS` | Tabla de teclas a órdenes (S, A, R, P, K y flechas) |
| `leer_argumentos()` | Lee `--sin-camara`, `--sin-voz`, `--auriculares`, `--camara N` y `--mic N` |
| `aplicar()` | Traduce lo que devuelve el asistente en voz (leer, pausar, seguir) y reinicia el menú y los gestos |
| `ejecutar()` | Convierte una acción de gesto en una orden; la palma alterna pausa y seguir |
| `miniatura()` | Convierte el fotograma de la cámara en una imagen de Pygame |
| `iniciar_voz()` | Arranca la voz de entrada o explica por qué no puede y sigue sin ella |
| `estado_voz()` | Texto corto con lo que hace la voz («te escucho», «he oído …») |
| `main()` | Bucle principal: eventos, voz, cámara, estado y dibujo (60 FPS) |

**Decisiones:** el bucle no decide nada: solo transmite órdenes al asistente. Un fallo de cámara o micrófono no detiene el programa. Una pausa de 700 ms tras cada orden evita duplicados entre canales.

### 5.3 `asistente.py`: lógica

**Bibliotecas:** `json`, `re`, `pathlib`. No depende de la pantalla, el sonido ni la cámara, así que se puede probar sin ellos (`consola.py`).

| Elemento | Qué hace |
|---|---|
| `SELECCION`, `LEYENDO`, `FIN` | Los tres estados |
| `load_recipes()` | Lee `recetas.json` y devuelve las recetas en orden |
| `ruta_imagen()`, `_buscar()`, `imagen_de()` | Encuentran la foto de un plato o un paso por convención de nombres |
| `to_spoken()` | Ajusta el texto solo para la voz («1» a «un/una», «mousse» a «mus») |
| `_lista_natural()` | Une los ingredientes en «a, b y c» |
| `build_stages()` | Crea las etapas: la 0 son los ingredientes (generados desde la lista) y las demás, los pasos |
| `Assistant` | Guarda el estado (fase, receta, paso, pausa) y los textos e imagen actuales |
| `Assistant.handle()` | **El núcleo:** recibe una orden y cambia el estado; devuelve qué hacer con la voz («leer», «cortar», «seguir» o nada) |
| `Assistant.go_selection()`, `_go_fin()`, `_show_step()` | Preparan lo que se muestra y se dice en cada fase |

**Decisión:** el asistente solo conoce **órdenes**, no su origen. Esto garantiza que gestos, voz y teclado se comporten igual.

### 5.4 `recetas.json`: datos

**Estructura de cada receta:** `id`, `nombre`, `alias` (palabras que se pueden decir para elegirla), `ingredientes` (lista de textos) y `pasos` (lista de textos). No contiene imágenes: se asignan por nombre de fichero. **Decisión:** separar los datos del código permite añadir una receta sin tocar el programa.

### 5.5 `gestos.py`: cámara y gestos

**Bibliotecas:** `mediapipe`, `cv2` (OpenCV), `threading`, `math`, `time`, `collections`, `dataclasses`.

| Elemento | Qué hace |
|---|---|
| `dedos_extendidos()` | Dice qué dedos están extendidos comparando distancias |
| `postura()` | Convierte los dedos de una mano en INDICE, DOS, PULGAR o PALMA |
| `etiqueta_de()` | Con una mano, su postura; con dos, el número (suma de dedos) |
| `Smoother` | Vota sobre los últimos 7 fotogramas para quitar el parpadeo |
| `a_pantalla()` | Convierte la posición del dedo en la cámara a la de la ventana |
| `Resultado` | Lo que la cámara entrega: gesto estable, punta del dedo, miniatura |
| `Camara` | Hilo que lee la cámara y MediaPipe y guarda el último resultado |
| `ControlGestos` | Decide qué significa el gesto en la fase actual y aplica permanencia, disparo único y bloqueo |
| `Salida` | Lo que `ControlGestos` devuelve: cursor, texto, progreso y acción |

**Decisiones:** distancias en lugar de coordenadas (funciona con la mano inclinada), el pulgar se ignora salvo en «repetir», y el cursor se suaviza para que no tiemble.

### 5.6 `voz.py`: voz de entrada

**Bibliotecas:** `vosk`, `sounddevice`, `numpy`, `json`, `queue`, `threading`, `time`, `pathlib`.

| Elemento | Qué hace |
|---|---|
| `ORDENES` | Palabras de cada orden |
| `vocabulario()` | Lista de frases que se escuchan ahora según la fase y si el asistente está hablando |
| `elegir_frase()` | Encuentra la frase del vocabulario que corresponde al texto oído |
| `buscar_modelo()` | Localiza la carpeta del modelo de Vosk |
| `_Convertidor` | Pasa el audio del micrófono a 16 kHz y mono, y aplica la ganancia |
| `abrir_microfono()` | Abre el micrófono probando varias configuraciones, porque algunos micrófonos de portátil no admiten 16 kHz mono |
| `Escucha` | Hilo que escucha, reconoce, aplica el modo seguro y la cola de eco, y deja las órdenes en una cola |

**Decisiones:** vocabulario cerrado por fase (más precisión), modo seguro mientras el asistente habla, y descarte de resultados poco seguros.

### 5.7 `habla.py`: voz de salida

**Bibliotecas:** `pyttsx3` (dentro del proceso hijo), `subprocess`, `threading`, `sys`.

| Elemento | Qué hace |
|---|---|
| `_CODIGO` | Programa del proceso hijo: elige la voz en español, lee el texto y envía la posición de cada palabra |
| `_una_palabra_antes()` | Calcula desde dónde reanudar (una palabra antes) |
| `Speaker.say()` | Lee un texto desde el principio |
| `Speaker.pause()` | Mata el proceso, y la voz se calla al instante |
| `Speaker.resume()` | Vuelve a leer desde la última palabra |
| `Speaker.stop()`, `speaking` | Parar del todo y saber si está hablando |

**Decisión:** cada lectura es un **proceso aparte**. Reutilizar el motor en un hilo dejaba de hablar tras la primera lectura; con un proceso por lectura, cada una es independiente y **pausar es matar el proceso**.

### 5.8 `interfaz.py`: pantallas

**Bibliotecas:** `pygame`, `PIL` (Pillow), `math`, `os`.

| Elemento | Qué hace |
|---|---|
| `fuente()` | Carga las fuentes de Windows directamente (Segoe UI, Ink Free) |
| `dividir_texto()`, `ajustar_texto()`, `bloque_texto()` | Ajustan el texto al hueco con la letra más grande posible |
| `Imagenes` | Carga las fotos con Pillow (cualquier formato), las escala sin recortar y las guarda en memoria |
| `calcular_tarjetas()` | Coloca las tarjetas de recetas en cuadrícula |
| `Permanencia` | Elige una tarjeta cuando el cursor se queda encima 1,5 s; se «arma» al salir o moverse 40 píxeles |
| `marco()` | Recuadro con sombra |
| `Interfaz` | Dibuja la fase actual leyendo el estado del asistente |
| `Interfaz._menu()`, `_ingredientes()`, `_paso()` | Pantalla de selección, libreta de ingredientes y pantalla de un paso o del final |
| `Interfaz._filas_leyenda()`, `_pie()` | Leyenda con todas las entradas de cada acción, estado del gesto y de la voz y miniatura de cámara |

**Decisiones:** diseño relativo (vale en ventana y en pantalla completa); no usar `pygame.font.SysFont` porque falla en algunos Windows; foto entera sin recortar; la interfaz solo lee el estado y dibuja.

### 5.9 Herramientas auxiliares

| Fichero | Bibliotecas | Qué hace |
|---|---|---|
| `consola.py` | `asistente`, `habla` | Prueba la lógica con teclas (`s`, `a`, `r`, `p`, `k`, `1` a `6`) y voz real, sin ventana |
| `diagnostico_camara.py` | `cv2`, `mediapipe`, `gestos` | Muestra la cámara con los puntos, los dedos detectados y la postura |
| `diagnostico_voz.py` | `sounddevice`, `vosk`, `numpy`, `voz` | Lista micrófonos, muestra el nivel, dice qué oye y sugiere ganancia |
| `comprobar_imagenes.py` | `Pillow` | Informa de imágenes ausentes, con nombre incorrecto o con formato distinto a su extensión |
| `convertir_imagenes.py` | `Pillow` | Convierte a JPEG o PNG real, corrige la orientación y guarda copia de los originales |

### 5.10 Bibliotecas externas

| Biblioteca | Para qué se usa | Por qué esta | Limitación |
|---|---|---|---|
| **Pygame** | Ventana, dibujo, eventos y reloj | Fuentes con tildes, imágenes y pantalla completa de forma sencilla | `SysFont` falla en algunos Windows; se evitó cargando los archivos de fuente |
| **Pillow** | Leer, reescalar y convertir imágenes | Abre muchos formatos (JPEG, PNG, WEBP, AVIF) | |
| **MediaPipe** (0.10.21) | Detectar la mano y sus 21 puntos | Rápido en CPU y sin entrenar nada | Se fija esa versión porque conserva la API `mp.solutions`; las posteriores la eliminan |
| **OpenCV** | Leer la cámara, voltear y reescalar imágenes | Estándar de visión por computador | |
| **NumPy** | Arrays y conversión del audio | Base de MediaPipe y del audio | MediaPipe exige la serie 1.x |
| **pyttsx3** (con pywin32 y comtypes) | Síntesis de voz con las voces de Windows | Sin internet y sin coste | Voz poco natural; solo Windows con voz española |
| **Vosk** (modelo `small-es-0.42`) | Reconocer voz sin internet | Ligero, rápido en CPU, admite restringir el vocabulario | El modelo pequeño es menos preciso que los grandes |
| **sounddevice** | Captar el audio del micrófono | Sencillo y con soporte en Windows | Algunos micrófonos de portátil no admiten 16 kHz mono (resuelto probando configuraciones) |
| **Biblioteca estándar** | `json`, `re`, `pathlib`, `math`, `time`, `threading`, `queue`, `subprocess`, `collections`, `dataclasses` | Sin dependencias extra | |

---

## 6. Pruebas y resultados observados

**Qué se comprobó durante el desarrollo:**

- La **lógica** se probó con `consola.py`, sin cámara ni micrófono, recorriendo todas las fases.
- Las **imágenes** se validaron con `comprobar_imagenes.py` (51 imágenes: 6 platos y 45 pasos) y se corrigieron con `convertir_imagenes.py`.
- Los **gestos** con cámara funcionaron correctamente en el entorno de pruebas: cursor con el dedo, selección, siguiente, anterior, repetir, pausa y salida con la palma.
- La **voz de entrada** reconoció «siguiente», «pausar», «repetir» y «atrás» con seguridad 1,00 usando unos **auriculares con micrófono**.
- Con el **micrófono integrado del portátil** (un conjunto de micrófonos digitales), la configuración por defecto no captó voz, y otras vías de Windows dieron errores de canales o frecuencia de muestreo. Se añadió la apertura con varias configuraciones y una ganancia ajustable, **pendiente de verificar con ese micrófono**.

**Qué no se hizo:**

- **Evaluación con usuarios.** El borrador planteaba 3 participantes preparando una receta sin tocar el equipo, midiendo el acierto de la voz frente al ruido, la facilidad para aprender los gestos y el tiempo total. Queda pendiente.
- **Medición de latencias.** Los tiempos de los apartados 3.6 y 4.3 son los parámetros fijados y estimaciones a partir de ellos, no medidas con instrumentos.
- **Pruebas con ruido de cocina real**, distancias distintas y condiciones de luz variadas.

---

## 7. Mejoras futuras

| Mejora | Motivo |
|---|---|
| **Voz sin auriculares** | Hoy, sin auriculares, el asistente se oye a sí mismo y el micrófono del portátil capta poco. Opciones: cancelación de eco, detección de actividad de voz, activar la escucha con una palabra clave o un gesto, y un micrófono externo direccional |
| **Voz de salida más natural** | Sustituir la voz de Windows por una neuronal local (por ejemplo, Piper) que suene menos robótica y no dependa de Windows |
| **Cambio automático de canal según el ruido** | Medir el nivel de ruido y desactivar la voz o avisar al usuario, como planteaba el borrador |
| **Temporizadores y conversiones** | Programar «10 minutos de horno» por voz o gesto, y convertir unidades |
| **Gestos dinámicos** | Reconocer deslizar la mano, con un clasificador entrenado, para avanzar sin permanencia |
| **Calibración de la cámara** | Ajustar la distancia y el tamaño de la mano, y la zona útil, por usuario |
| **Escalado de raciones** | Multiplicar los ingredientes según el número de comensales |
| **Editor de recetas** | Añadir recetas sin editar el fichero JSON |
| **Accesibilidad** | Tamaño de letra y velocidad de la voz ajustables, modos de alto contraste y evaluación con personas con discapacidad |
| **Evaluación con usuarios** | Realizar las pruebas del borrador y medir latencias y acierto de forma sistemática |
| **Pruebas automáticas** | Tests de la máquina de estados y del vocabulario de voz |
| **Multiplataforma** | Hoy es solo Windows (voz de salida y rutas); portarlo a otros sistemas |
| **Reconocimiento visual de ingredientes** | Verificar con la cámara que se tiene el ingrediente correcto, como planteaba el borrador |

---

## 8. Conclusiones

- Se ha construido un **asistente multimodal funcional** que guía por seis recetas con imagen, texto y voz, y que se controla por **gestos, voz o teclado** con las mismas órdenes.
- La decisión más importante fue separar **quién da la orden** de **qué significa la orden**. Un único componente decide el estado, así que los canales se pueden combinar sin contradicciones y cada uno se puede mejorar o sustituir sin tocar la lógica.
- **Ningún canal es suficiente por sí solo.** En una cocina, la voz sufre con el ruido y los gestos con la luz y las manos ocupadas. La redundancia entre canales y la leyenda que muestra todas las formas de dar cada orden convierten esas limitaciones en una elección del usuario.
- La **fiabilidad** se consiguió con capas de protección: voto de fotogramas, tiempos de permanencia, disparo único, vocabularios cerrados por fase, modo seguro contra el eco y umbrales de seguridad. El coste es **latencia**: de 0,5 a 1,7 s por orden con gestos.
- Las **principales limitaciones** son la dependencia del micrófono (hoy conviene usar auriculares con micrófono), la voz de salida sintética y la falta de una evaluación con usuarios y de mediciones formales.
- El sistema cumple el objetivo de **cocinar sin tocar el dispositivo** y deja una base clara para las mejoras propuestas.
