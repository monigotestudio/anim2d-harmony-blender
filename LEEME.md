# Anim2D: Harmony → Blender (Grease Pencil)

*[English version: README.md](README.md)*

![Espacio de trabajo 2D Animation de Blender con la extensión 2D Animation Tools: un dibujo de Grease Pencil sobre un disco de animación que gira con el lienzo](docs/images/animation-disc.png)

Exporta capas de dibujo de **Toon Boom Harmony** como SVG y las monta en **Blender** como objetos de Grease Pencil, ya en un entorno 2D, a la misma escala y posición que en Harmony.

Con un botón dentro de Harmony: eliges la capa en un diálogo, y el script crea el Composite vectorial y el Write SVG, renderiza la carpeta `frames` y abre Blender con todo importado.

¿Solo tienes Harmony 22? Hay una [versión específica para Harmony 22](#versión-específica-para-harmony-22-windows).

Probado en: Harmony Premium 25.2 (macOS, interfaz en español) y Harmony Premium 24 (Windows 11), los dos con Blender 5.3.
Los scripts y el instalador de Windows están probados. Si algo falla en tu equipo, cuéntanoslo en un issue.

![Equivalencias Harmony / Blender: dónde está cada herramienta de Harmony en Blender con la extensión 2D Animation Tools](docs/images/equivalencias.png)

### Los botones de Harmony

| | Botón | Qué hace | Estado |
|---|---|---|---|
| <img src="harmony/script-icons/Anim2D_ExportSetup.png" width="64" alt=""> | **Anim2D_ExportSetup** | Eliges capas, se renderizan en SVG y se abre Blender con todo importado. | Estable |
| <img src="harmony/script-icons/Anim2D_ExportDrawings.png" width="64" alt=""> | **Anim2D_ExportDrawings** | Exporta todos los dibujos de la escena para reconstruirla entera en Blender desde el `.xstage`. | **Experimental** |
| <img src="harmony/script-icons/Anim2D_OpenInBlender.png" width="64" alt=""> | **Anim2D_OpenInBlender** | Abre Blender con una carpeta `frames` ya renderizada. | Estable |
| <img src="harmony/script-icons/Anim2D_ExportRemove.png" width="64" alt=""> | **Anim2D_ExportRemove** | Borra los nodos `A2D_` que creó la exportación. | Estable |

> [!WARNING]
> **La exportación de la escena completa todavía está incompleta.** Reconstruir la escena desde el `.xstage` funciona, pero el movimiento lateral y vertical de la cámara sale desplazado, los dibujos bitmap salen vacíos y las curvas, el sesgo, la rotación 3D y los efectos no se trasladan. Los detalles están en «Estado y límites», en el apartado 4b. La exportación por capas (`Anim2D_ExportSetup`) no tiene estas limitaciones.

Licencia: **GPL-3.0-or-later** (ver [LICENSE](LICENSE) y [NOTICE.md](NOTICE.md)).

---

## Actualizaciones automáticas (repositorio de extensiones de Blender)

Añade este repositorio una vez y Blender comprobará si hay versiones nuevas y te ofrecerá **Actualizar**:

1. Blender > Editar > Preferencias > Obtener extensiones > Repositorios (la flecha de arriba a la derecha) > **+** > *Añadir repositorio remoto*.
2. URL: `https://raw.githubusercontent.com/monigotestudio/anim2d-harmony-blender/main/docs/extensions/index.json`
3. Ponle un nombre, por ejemplo «Monigotes 2D», deja activado *Comprobar actualizaciones al iniciar* y activa *Permitir acceso en línea* si Blender lo pide.
4. Instala **2D Animation Tools** desde la lista. Las actualizaciones aparecerán después en la pestaña *Extensiones* con un botón Actualizar.

(Mantenimiento: tras subir la versión ejecuta `python3 tools/make_extension_repo.py` y haz push; regenera `docs/extensions/`.)

## Versión específica para Harmony 22 (Windows)

Harmony 22 no tiene el nodo de escritura SVG, así que el botón principal no funciona ahí. Para los equipos que solo tienen Harmony 22 hay una **versión aparte, `Anim22`**, con archivos propios. No toca ni sustituye los scripts `Anim2D_*` de arriba.

- Lee los dibujos vectoriales directamente con scripting (`Drawing.getData`) y escribe un SVG por dibujo; después Blender 5.x reconstruye la escena a partir del `.xstage` y esos SVG.
- Dos botones en la barra de scripts de Harmony: **Anim22_Export** (un diálogo te deja elegir las capas, o todas, con barra de progreso y botón Cancelar) y **Anim22_Blender** (lo mismo y después crea un `.blend` junto a la escena y lo abre en Blender).
- Solo se exportan capas de dibujo vectoriales. Las imágenes de fondo, los rellenos y los degradados **aún no** están resueltos.
- Probado en Harmony 22 Premium + Blender 5.3 (Windows) con una escena real: 6 capas, 144 dibujos importados, el encuadre coincide con Harmony en el fotograma 1. No está verificado cómo se mueven las capas y la cámara a lo largo de la animación, y el instalador `install_windows_22.ps1` aún no se ha ejecutado en otro equipo (los scripts sí se probaron instalados a mano).

Instalación (Windows): descomprime, abre PowerShell **en la carpeta descomprimida** y ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows_22.ps1
```

`-ExecutionPolicy Bypass` solo afecta a esta ejecución. El instalador copia los scripts a `...\Toon Boom Harmony Premium\2200-scripts` y busca el Blender más nuevo; reinicia Harmony 22 y activa la barra de scripts (Ventana > Barras de herramientas > Scripts). Archivos: `harmony/v22/` (scripts, iconos y `buttonlist.xml`), `blender/anim22_build.py`, `install_windows_22.ps1`.

## 1. Contenido del paquete

```
anim2d-harmony-blender/
├── README.md / LEEME.md      documentación (inglés / español)
├── LICENSE, NOTICE.md        licencia GPL-3.0 y créditos de terceros
├── CHANGELOG.md              historial de versiones
├── install_mac.command       instalador para macOS
├── install_windows.ps1       instalador para Windows
├── install_windows_22.ps1    instalador para Harmony 22 (versión Anim22 aparte)
├── harmony/
│   ├── Anim2D_ExportSetup.js     botón principal: diálogo + nodos + render + abrir Blender
│   ├── Anim2D_ExportDrawings.js  (v1) dibujos en SVG por capa, para reconstruir el .blend
│   ├── Anim2D_OpenInBlender.js   solo abre Blender con la carpeta frames ya renderizada
│   ├── Anim2D_ExportRemove.js    quita los nodos y elementos A2D_ creados
│   ├── buttonlist.xml            registra los 4 botones
│   ├── script-icons/*.png        iconos de los botones
│   └── v22/                      versión Anim22 para Harmony 22 (scripts, iconos y buttonlist propios)
├── blender/
│   ├── harmony_gp_import.py      importador (add-on de Blender: carpeta frames y escena .xstage, todo en un archivo)
│   ├── harmony_xstage.py         lector del .xstage (ya incluido en el add-on, para uso por terminal)
│   ├── harmony_scene_to_blend.py constructor del .blend (ya incluido en el add-on, para uso por terminal)
│   └── anim2d_tools/             (opcional) código de la extensión Blender "2D Animation Tools"
└── tools/build_extension.sh  genera anim2d_tools-<versión>.zip para instalar en Blender
```

## 2. Requisitos

- Toon Boom Harmony Premium 24 o 25 (los scripts son QtScript/ES5).
- Blender **5.0 o superior** (usa el importador nativo de SVG a Grease Pencil, `wm.grease_pencil_import_svg`).
- La escena de Harmony debe estar en una carpeta **donde Harmony pueda crear subcarpetas** (ver «Problemas»).

## 3. Instalación

### macOS (automática)
1. Descomprime el zip.
2. Doble clic en `install_mac.command` (si macOS lo bloquea: clic derecho → Abrir).
3. El instalador:
   - localiza la carpeta de scripts de Harmony (`~/Library/Preferences/Toon Boom Animation/Toon Boom Harmony Premium/2500-scripts`);
   - busca Harmony y Blender en `/Applications`;
   - copia los scripts, el importador y los iconos;
   - escribe las rutas en los scripts;
   - añade los 4 botones a `buttonlist.xml` sin tocar los que ya tengas.
4. Reinicia Harmony.

### Windows (automática)
1. Descomprime el zip.
2. Abre PowerShell **en la carpeta descomprimida**: en el Explorador de archivos, haz clic en la barra de direcciones, escribe `powershell` y pulsa Intro.
3. Ejecuta:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
   ```
   `-ExecutionPolicy Bypass` solo afecta a esta ejecución, así que no tienes que cambiar ningún ajuste del sistema. (Clic derecho → «Ejecutar con PowerShell» también funciona si tu política de ejecución lo permite.)
4. Reinicia Harmony.

Hace lo mismo que el de macOS, con las carpetas `%APPDATA%\Toon Boom Animation\...` y `C:\Program Files\...`.
Elige el Harmony que coincide con la carpeta de scripts (`2400-scripts` → Harmony 24) y el Blender más nuevo. En Windows los scripts lanzan Harmony (`-batch`) y Blender mediante un pequeño `.bat` escrito en tu carpeta `%TEMP%`, porque `Process2` de Harmony no pone comillas a las rutas con espacios (Blender avisaría «The file is not a valid Blender file»). No hay nada que configurar.

### Instalación manual
1. Copia a la carpeta de scripts de Harmony (`…/Toon Boom Harmony Premium/2500-scripts/`):
   - los 4 `.js` de `harmony/`, `buttonlist.xml` (o añade sus 4 líneas al tuyo), la carpeta `script-icons/` y `blender/harmony_gp_import.py`.
2. Abre `Anim2D_ExportSetup.js` y `Anim2D_OpenInBlender.js` y sustituye:
   - `__HARMONY_BIN__` → ruta del ejecutable de Harmony
     (macOS: `/Applications/Toon Boom Harmony 25.2 Premium/Harmony 25.2 Premium.app/Contents/MacOS/Harmony Premium`);
   - `__BLENDER_BIN__` → ruta del ejecutable de Blender
     (macOS: `/Applications/Blender.app/Contents/MacOS/Blender`; Windows: `C:/Program Files/Blender Foundation/Blender 5.0/blender.exe`);
   - `__IMPORTER__` → ruta completa de `harmony_gp_import.py` ya copiado.
   En Windows usa barras normales `/`.
3. Reinicia Harmony.

### Mostrar los botones en Harmony
Ventanas → Barras de herramientas → activa la barra de scripts. Si no aparece, abre Ventanas → Editor de comandos y pulsa «Actualizar».

### Opcional: importador también dentro de Blender
Blender → Edit → Preferences → Add-ons → «Install from Disk…» → `blender/harmony_gp_import.py`. Aparece en **File → Import → Harmony SVG frames (carpeta)** (y también la entrada «Escena de Harmony (.xstage)», ver 4b). Sirve para reimportar una carpeta `frames` sin pasar por Harmony.
(La extensión `anim2d_tools-<versión>.zip` es independiente; descárgala de la página de *Releases* o genérala con `tools/build_extension.sh`: herramientas de timing, onion skin estilo Harmony, etc.; se instala igual desde Preferences → Get Extensions → Install from Disk.)

## 4. Uso

1. En Harmony, abre y **guarda** tu escena.
2. Pulsa el botón del cubo (**Anim2D_ExportSetup**).
3. En el diálogo elige:
   - **Capa a exportar**: una capa concreta, «Selección actual en el Node View» o «Todas las capas de dibujo».
   - **Renderizar los SVG en la carpeta frames** (activado por defecto).
   - **Abrir Blender al terminar**.
4. Pulsa «Exportar». El script:
   - crea `A2D_Comp_<capa>` (Composite en modo vector) y `A2D_Write_<capa>` (Write en SVG, `frames/final-<capa>-0001.svg`, …);
   - guarda la escena y renderiza con `Harmony -batch`;
   - escribe `anim2d_scene.json` (resolución y fps) junto a la escena;
   - abre Blender e importa todo.
5. En Blender encontrarás, en la colección `Harmony`, un objeto de Grease Pencil por capa, con un dibujo por cambio (las exposiciones repetidas son una sola), la resolución y los fps de Harmony, una cámara ortográfica frontal ajustada al encuadre y la vista de cámara activa.

**Quitar la configuración:** botón **Anim2D_ExportRemove** (borra los nodos y elementos `A2D_`). Volver a exportar la misma capa reconstruye los nodos automáticamente.

**Solo abrir Blender** (si ya renderizaste): botón **Anim2D_OpenInBlender**.

### Por qué cuadra la escala
Harmony escribe cada SVG como el encuadre completo de la cámara (por ejemplo 304,8 × 171,45 mm). El importador lo coloca sin recentrar, a tamaño real y centrado en el origen, así que todos los dibujos caen en el mismo sitio sin necesidad de marcas de pivote. (Si algún día necesitas marcas de pivote, en `Anim2D_ExportSetup.js` se activan con `usePivots: true`.)

## 4b. Reconstruir un .blend desde cero a partir del .xstage (experimental, incompleto)

Segunda vía, independiente de la anterior. En vez de exportar fotogramas ya renderizados, lee la carta de rodaje real de la escena (`.xstage`) y los dibujos en vectores, y monta la escena en Blender.

### Uso
1. **Una vez por escena, en Harmony:** guarda y pulsa **Anim2D_ExportDrawings**. Escribe cada dibujo de cada capa como SVG, en coordenadas del modelo (sin cámara ni pegs), en `<escena>/anim2d_drawings/<elemento>/<dibujo>.svg`. Los colores salen ya resueltos en el SVG, así que no se leen las paletas. También escribe `anim2d_drawings/calib.txt`, un diagnóstico de unidades que sirve para afinar la cámara (ver «Estado»).
2. **Instalar el add-on en Blender (una vez):** `Editar > Preferencias > Add-ons > Instalar desde disco` → `blender/harmony_gp_import.py`. Es **un único archivo**: lleva dentro el lector del `.xstage` y el constructor, no necesita los otros dos `.py`. Si ya tenías una versión anterior, quítala, reinicia Blender y vuelve a instalar.
3. **Importar:** `Archivo > Importar > Escena de Harmony (.xstage)`. Elige el `.xstage` (vale cualquier archivo de la carpeta de la escena: busca el `.xstage` por su cuenta). Los dibujos se buscan en `anim2d_drawings` junto al `.xstage`. Opciones: «Incluir capas desactivadas» y «Empezar de cero» (vacía la escena actual, activada por defecto).

Alternativa por terminal (genera y guarda un `.blend`):
```
/Applications/Blender.app/Contents/MacOS/Blender -b --python harmony_scene_to_blend.py -- \
    "/ruta/escena/escena.xstage" "/ruta/escena/anim2d_drawings" salida.blend [--disabled]
```
(`harmony_scene_to_blend.py` y `harmony_xstage.py` deben estar en la misma carpeta.)

### Qué se crea
- Resolución, fps y rango de fotogramas de la escena de Harmony; el audio si el `.wav` está en `<escena>/audio/`.
- **Un objeto de Grease Pencil por capa de Harmony**, con una capa GP del mismo nombre. Cada dibujo va en su fotograma de la carta de rodaje (un dibujo por cambio de exposición, los huecos quedan en blanco).
- El movimiento de cada capa (posición, rotación, escala de la capa más sus pegs) animado en el propio objeto, **con claves solo donde hay movimiento**.
- El orden de apilado del árbol de nodos (profundidad Z).
- Una cámara en perspectiva `Harmony_Cam` con el movimiento de la cámara de Harmony, incluida su cadena de pegs (`Camera_Peg`).
- Se saltan: las capas desactivadas, todo lo que hay dentro de un grupo desactivado y los nodos sin dibujos expuestos (efectos, etc.).

### Cómo se mide
El encuadre de Harmony en esta escena es de **16 × 9 campos** (1920×1080), la cámara está a 12 campos de distancia y 1 campo = 416,67 unidades de dibujo. Con eso el tamaño de los dibujos y el zoom coinciden con Harmony en las comprobaciones hechas (fotogramas 1 y 115 de una escena real).

### Estado y límites (v1)
- **Posición de la cámara: aún desplazada.** El tamaño y el zoom coinciden, pero el movimiento lateral y vertical de la cámara sale mayor que en Harmony (medido: alrededor de la mitad en horizontal). Todavía no se sabe la unidad exacta de las posiciones de los pegs de cámara. Para fijarla hace falta el `calib.txt` que escribe **Anim2D_ExportDrawings** (hay que reiniciar Harmony para que cargue la versión actual del script). Mientras tanto, el encuadre de la cámara hay que corregirlo a mano.
- Las capas con pegs propios usan la misma lectura de posiciones, así que pueden tener el mismo problema; no se ha comprobado.
- Los dibujos que son bitmap (por ejemplo un fondo `.psd` o `.png`) salen vacíos: solo se exportan vectores.
- No se interpolan las curvas Bézier ni de velocidad (se usa interpolación lineal entre claves), ni el sesgo, ni la rotación 3D, ni los efectos. El grosor variable de los trazos se aproxima con la media.
- Probado con una escena de producción real (5 capas con dibujos, 160 fotogramas a 25 fps) y con SVG de esa escena. Los colores y la importación completa dentro de la interfaz de Blender se han visto, pero no se ha comprobado cada fotograma.

## 5. Configuración (inicio de `Anim2D_ExportSetup.js`)

| Opción | Por defecto | Qué hace |
|---|---|---|
| `autoRender` | `true` | valor inicial de la casilla de renderizado |
| `openBlender` | `true` | valor inicial de la casilla de Blender |
| `usePivots` | `false` | crea además una capa de marcas de pivote |
| `filePattern` | `frames/final-%NAME%-` | carpeta y prefijo de los SVG |
| `harmonyBin`, `blenderBin`, `importer` | (instalador) | rutas |

Opciones del importador de Blender (panel del operador): escala (por defecto 10), «Respetar encuadre de Harmony», «Quitar marcas de pivote», «Preparar entorno 2D».

## 6. Problemas conocidos

- **Blender se abre y dice «The file is not a valid Blender file»** (Windows): usa la versión 0.2.0 o posterior de los scripts y **reinicia Harmony** después de copiarlos (Harmony guarda los scripts en memoria).
- **No aparecen los botones**: activa *Ventanas → Barras de herramientas → Scripts* y reinicia Harmony. Cada versión de Harmony tiene su carpeta (`2400-scripts` para la 24, `2500-scripts` para la 25).

- **«No se puede crear la carpeta para el elemento…» al guardar**: Harmony no puede escribir dentro de la carpeta de la escena. Pasó con una escena en `Descargas`. Mueve la escena a otra ubicación (Escritorio, Documentos, un disco de trabajo).
- **No salen SVG nuevos en `frames`**: mira Ventanas → Registro de mensajes y busca las líneas `[Anim2D]`. Comprueba que `harmonyBin` apunta al ejecutable correcto. Puedes renderizar a mano con Archivo → Renderizar nodos de escritura y luego usar el botón Anim2D_OpenInBlender.
- **Tu Write antiguo también se renderiza**: `-batch` procesa todos los Write activos. Desactiva los que no quieras.
- **Escena guardada automáticamente**: el script guarda la escena antes de renderizar.
- **El botón no aparece**: comprueba que los PNG están en `script-icons/` y que `buttonlist.xml` tiene las 4 líneas; reinicia Harmony.
- **Capas dentro de grupos**: se listan con su ruta (`Grupo/Capa`), pero los nodos nuevos se crean en la raíz; no probado con grupos complejos.
- **macOS bloquea el script al descargarlo**: clic derecho → Abrir, o `xattr -d com.apple.quarantine install_mac.command`.

## 7. Desinstalar
1. En Harmony, pulsa **Anim2D_ExportRemove** en cada escena donde hayas exportado.
2. Borra de la carpeta de scripts: `Anim2D_*.js`, `harmony_gp_import.py`, `harmony_xstage.py`, `harmony_scene_to_blend.py`, `script-icons/Anim2D_*.png` y las líneas `Anim2D_` de `buttonlist.xml`.

## 8. Contribuir
Los informes de errores y las pruebas en otras versiones son muy bienvenidos, sobre todo:
- otras versiones de Harmony (22, 24) y de Blender;
- el `calib.txt` de tus escenas, para corregir el desplazamiento de la cámara en la vía `.xstage`.

Abre un *issue* con la plantilla de error e indica sistema, versiones y las líneas `[Anim2D]` del Registro de mensajes de Harmony.

## 9. Autoría
Hecho por **Monigotes Estudio 2.0** — [info@monigotestudio.com](mailto:info@monigotestudio.com).
Si necesitas integrarlo en el pipeline de tu estudio o una herramienta a medida, escríbenos.

## 10. Licencia
GPL-3.0-or-later. Puedes usarlo, modificarlo y redistribuirlo, también en proyectos comerciales; si distribuyes una versión modificada, tiene que seguir siendo GPL y con su código fuente. Ver [LICENSE](LICENSE) y [NOTICE.md](NOTICE.md).

No está afiliado a Toon Boom Animation ni a la Blender Foundation. «Toon Boom» y «Harmony» son marcas de Toon Boom Animation Inc.; «Blender» es una marca de la Blender Foundation.
