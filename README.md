# K552 Studio

Configurador para el teclado **Redragon Kumara K552 RGB** (USB `0C45:5004`), escrito desde cero
para reemplazar al programa oficial. No usa driver, no pide administrador y no necesita internet.

> **Proyecto independiente y sin fines de lucro.** No está afiliado, respaldado ni patrocinado por
> Redragon. "Redragon" y "Kumara" son marcas de su propietario y aquí solo se usan para indicar con qué
> teclado es compatible. No incluye código, imágenes ni archivos del programa oficial.

## Instalar

Descarga **`K552Studio-Setup-x.y.z.exe`** desde *Releases* y ejecútalo. Se instala solo para tu usuario
(sin administrador) y crea accesos en el menú Inicio. Se desinstala desde *Configuración → Aplicaciones*.
Requiere Windows 10/11 con Microsoft Edge (viene incluido).

Como el instalador no está firmado digitalmente, Windows SmartScreen puede avisar la primera vez:
*Más información → Ejecutar de todas formas*.

## Ejecutar desde el código

Doble clic en **`Abrir K552 Studio.bat`** (o `python main.py`). Requiere Python 3.10+.
Sin dependencias externas: usa la API HID de Windows por `ctypes`.

Para compilar el instalador: `powershell -File installer\build.ps1` (usa PyInstaller e Inno Setup 6).

## Qué hace

| Función | Estado en tu teclado |
|---|---|
| 19 efectos de iluminación (ola, respiración, reactivo, ondas, estrellas, visor…) | ✔ verificado (el teclado confirma cada trama) |
| Brillo (5 niveles), velocidad (6), dirección, color o multicolor | ✔ verificado |
| Colores por tecla, en tiempo real, 10 perfiles (FPS/MMO/MOBA/RTS + 6) | ✔ verificado con relectura de la memoria del teclado |
| Importar/exportar perfiles `.userd` del programa original | ✔ probado con tus archivos |
| Vista previa animada en vivo de cada efecto; reacciona a lo que tecleas | ✔ |
| Reconexión automática al desenchufar/enchufar | ✔ |
| Reasignar teclas (letras, modificadores, multimedia) | ✔ verificado con pulsación física (Bloq Despl → Pausa) |
| **Macros** (12): grabador, editor de pasos, texto con acentos, clics, pausas; una vez / repetir / bucle | ✔ verificado con pulsación física en el Bloc de notas (y prueba de punta a punta) |
| **Escenas**: guardar el efecto actual y recuperarlo con un clic | ✔ |
| **Perfiles por aplicación**: el teclado cambia de escena al abrir un juego/app | ✔ probado en vivo |
| **Apagado por inactividad** (1–60 min) | ✔ (test con reloj simulado) |
| **Modo juego**: bloquea la tecla Windows | ✔ |
| **Patrones** en el pintor: arcoíris, degradado, aleatorio, WASD | ✔ |
| **Bandeja del sistema** e **inicio con Windows** | ✔ |
| **Copia de seguridad** completa (exportar/restaurar JSON) | ✔ (resiste archivos dañados) |

### Cómo funcionan las macros

El protocolo para guardar macros *dentro* del teclado no aparece en ninguna captura ni fuente, y probar
comandos desconocidos en el firmware puede inutilizarlo. Por eso las macros son por software (como en el
programa original, que las reproducía con `keybd_event`):

1. La tecla elegida se reasigna en el teclado a una tecla "invisible" **F13–F24** (macro *n* → F(12+n)).
2. K552 Studio escucha **solo** esas teclas con `RegisterHotKey`. No instala un hook de teclado: el resto
   de lo que escribes nunca pasa por la app.
3. La macro **espera a que sueltes la tecla** y luego se reproduce con `SendInput`. Si escribiera con la
   tecla aún pulsada, la repetición automática de Windows se mezclaría con el texto: el Bloc de notas de
   Windows 11 perdía caracteres y repetía el último ("¡Hola !!!!!!"). El texto se escribe carácter a
   carácter (~6 ms) porque las apps con entrada asíncrona pierden caracteres si llegan en ráfaga.
   Las teclas que una macro deja pulsadas se sueltan siempre al terminar o al cancelarla.

Requisito: K552 Studio abierto o en la bandeja (activado por defecto al cerrar la ventana).
Las macros no escriben dentro de programas ejecutados como administrador (es una protección de Windows).

### Por qué no hay efectos animados desde el PC

Cada escritura de colores probablemente se graba en la memoria flash del teclado. Enviarlas de forma
continua (visualizador de música, etc.) la desgastaría. La app solo escribe cuando cambias algo.

## Correcciones respecto al programa original y al análisis previo

1. **Transporte equivocado.** La colección de control (`UsagePage 0xFF1C`) tiene *feature report* de
   **0 bytes**: `HidD_SetFeature` no puede funcionar. Se usan reportes IN/OUT de 64 B (`WriteFile`/`ReadFile`).
2. **El "contador" de `new 1.txt`** es el checksum de cabecera (`sum(trama[3:8])`) que el teclado devuelve
   en sus respuestas; no hay ningún contador.
3. **El "relleno heredado" no es necesario.** El firmware valida el checksum de la trama que recibe;
   relleno a cero funciona (verificado en el teclado).
4. **El mapa de teclas de la captura no es el de tu teclado.** El tuyo va por columnas de 6 filas
   (`índice = 6·columna + fila`), y los registros `0x03` que se creían "parámetros" son teclas multimedia.
5. **Comando de iluminación encontrado** (faltaba en el análisis): `0x06` parámetro `0x00` con
   `modo, brillo, velocidad, dirección, aleatorio, R, G, B`; colores por tecla con `0x11` (7 × 54 B) y lectura `0x10`.
6. **Diálogo robusto:** cada trama espera su respuesta y valida la cabecera; los reportes espontáneos del
   teclado se descartan en vez de desincronizar el intercambio.
7. **Seguridad:** sin `requireAdministrator`, sin `.bat` ejecutado desde carpeta escribible, sin driver;
   datos en `%LOCALAPPDATA%\K552Studio`; servidor solo en `127.0.0.1` con token por sesión.
8. **Filtro de dispositivo:** se filtra por VID **y** PID **y** UsagePage (tu webcam también es Sonix `0C45`).

9. **La lectura del mapa (`0x0F`) siempre devuelve el de fábrica**, aunque el teclado use uno reasignado.
   No sirve para verificar escrituras; la verificación real es una pulsación física.

## Probar el remapeo (30 segundos)

```
python tests/remap_check.py
```

Pulsa **Bloq Despl** (ScrLk) cuando lo pida. Si imprime `PAUSE`, el remapeo funciona (confirmado el 2026-12-01).
El mapa se restaura solo al terminar.

## Tests

```
python -m unittest tests.test_core       # 24 pruebas, sin hardware
python -m unittest tests.test_macro_e2e  # macro real: F24 -> RegisterHotKey -> SendInput -> ventana
python -m unittest tests.test_device     # 5 pruebas reversibles con el teclado (cierra antes la app)
```

## Estructura

```
main.py            lanzador (ventana propia, instancia única, cierre limpio)
k552/hid_win.py    HID nativo de Windows con timeouts
k552/protocol.py   tramas y checksum
k552/device.py     hilo del dispositivo: coalescencia, envío diferencial, reconexión
k552/layout.py     teclas → índice de LED y de mapa (verificados)
k552/userd.py      formato .userd del original
k552/store.py      configuración con guardado atómico
k552/macros.py     modelo, validación y reproductor de macros
k552/winapi.py     RegisterHotKey, SendInput, bandeja, inicio con Windows, inactividad
k552/automation.py perfiles por aplicación y apagado por inactividad
k552/server.py     API local + eventos en vivo
web/               interfaz (HTML/CSS/JS sin dependencias)
```

## Créditos y licencia

Código bajo licencia **MIT** (ver `LICENSE`). La documentación pública del protocolo EVision del proyecto
OpenRGB sirvió de referencia; el código es propio y cada comando se verificó contra el teclado.
