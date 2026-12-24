# Batuta

Manejar Windows 11 con las manos delante de la cámara y con la voz. Una isla flotante, arriba en la pantalla, cuenta
qué está entendiendo y enseña la música que suena. La cámara se analiza en el ordenador; la voz usa internet solo
después de decir «Oye Windows».

## Arrancar

Abre **Batuta** desde el menú Inicio o el escritorio. Arriba, en el centro de la pantalla, sale la
**isla**: si ya estaba abierta, da un salto para que la veas. Acerca el cursor y
pulsa **Cámara**. En **Ajustes**, **Por dentro** abre el visor (<http://localhost:8777>).

El ratón no se mueve hasta que actives **Mover mi ratón**. **F8** lo para desde cualquier ventana.

| Gesto | Qué hace |
|---|---|
| Solo el índice estirado | Mover el cursor |
| Juntar y separar pulgar e índice | Clic |
| Lo mismo dos veces en menos de un segundo | Doble clic |
| Juntarlos, esperar 0,8 s y mover la mano | Arrastrar |
| Mano abierta y juntar pulgar y corazón un instante | Clic derecho |
| Mano abierta y juntar el pulgar con el anular o el meñique un instante | Clic de la rueda |
| Índice y corazón estirados | Scroll: manda hacia dónde apuntan. Hacia arriba sube y hacia abajo baja, y cuanto más, más rápido; hacia la pantalla, se para (se puede invertir en **Ajustes**) |
| La mano en garra, a medio cerrar, como agarrando una ruedecita, y girarla | Volumen del ordenador: a la derecha sube y a la izquierda baja. De 0 a 100 en un giro; al abrir la mano se queda donde está |
| Mano abierta | El cursor espera mientras recolocas la mano |
| Puño mantenido 0,7 s | Pausa: se apaga todo. Repetirlo para seguir |

**Solo manda la mano derecha**; la otra no hace nada. En **Ajustes** se elige la izquierda o las dos: entonces manda
la primera que se vea, y solo pierde el sitio si está sin hacer nada y la otra apunta 0,4 s, o si se va.

**Si la cámara la pierde un momento**, se la espera 0,6 s (1 s si estás arrastrando, para que no se
caiga lo que llevas) y sigue donde estaba. Ese rato no cuenta para nada que haya que mantener.

**Mientras escribes** en el teclado, y hasta 0,8 s después, las manos no hacen nada.

**Cuando no la usas, la isla se minimiza**: se queda colgando del borde de arriba, con lo justo: tu
mano como la tengas elegida en **Ajustes**, qué estás haciendo y la carátula de lo que suena. Los avisos importantes salen también
así, y a los cuatro segundos se quedan en su símbolo. Al acercar el cursor se suelta del borde y se abre; al cambiar de canción asoma tres segundos, salvo que
estés manejando el ratón con la mano. En **Ajustes** puedes dejarla siempre entera.

**La música.** Carátula, por dónde va, pausa, anterior y siguiente, orden aleatorio, repetir y el volumen de Spotify (no el
del ordenador). No hay que iniciar sesión: usa los mandos de música de Windows, los mismos que las teclas
multimedia. Funciona con la cámara apagada. En **Ajustes** eliges que enseñe solo Spotify, todo lo que suene (también un vídeo
del navegador) o nada. Si Spotify está cerrado, sale un botón para abrirlo.

**La voz.** «Oye Windows, ábreme Chrome y busca YouTube», «Oye Windows, ¿cuál es la capital de España?». También vale «Oye
Groq», o el botón **Hablar** de la isla. Hace falta una clave gratuita de [Groq](https://console.groq.com/keys): se pone en
**Por dentro**, y Windows la guarda cifrada en `%APPDATA%\Batuta`, nunca en esta carpeta. Viene apagada.

- Sabe abrir programas, carpetas y páginas, buscar (Google, YouTube, Spotify, mapas, Wikipedia…), buscar archivos y
  carpetas por su nombre, el volumen, el brillo (la pantalla del portátil, o un monitor con DDC/CI), los mandos de la
  música, la cámara y el ratón de Batuta, enseñar el escritorio, bloquear la pantalla y contestar preguntas.
- **Ventanas.** «Minimiza Chrome», «maximiza esto», «enséñame Spotify», «mueve Claude a la pantalla pequeña». Las pantallas
  se llaman principal (la que lo sea en Windows), pequeña, grande, izquierda, derecha o la otra.
- **Se calla.** «Cállate», «para» o «déjalo» cortan lo que esté diciendo, sin llamarle antes.
- **Se puede seguir la charla.** Tras contestarte sigue escuchando 6 segundos, sin volver a llamarle («¿y el Barça?»).
  Recuerda las 10 últimas frases de los últimos 15 minutos, de aquí y del móvil, solo en memoria; en **Por dentro** se ven
  y se borran con **Empezar de cero**. Con la isla en mini, mientras escucha se queda pequeña.
- **Cerrar un programa, apagar, reiniciar y suspender** hay que confirmarlo con la frase entera («sí, apágalo») o el botón:
  un «sí» suelto no vale, porque lo puede decir un vídeo. Apagar y reiniciar esperan además 10 segundos, y se paran con
  un «no», con el botón o volviendo a llamarle.
- No puede borrar, comprar, enviar mensajes ni ejecutar comandos: la IA solo elige de una lista cerrada (`ordenes.py`).
- **Qué sale del ordenador:** mientras no le llamas, nada. Después, esa frase va a Groq, y lo que contesta en alto, a
  Microsoft, que lo lee con sus voces de Edge. Es una vía no oficial: si un día falla, la respuesta se queda escrita.
- El plan gratuito de Groq tiene un límite de consultas al día por modelo. Si se acaba el de uno, sigue otro. En **Por dentro**
  se ve cuántas quedan y cuándo vuelven a estar todas; también se lo puedes preguntar hablando.

**La isla** enseña tu mano dentro de la cámara: los bordes del recuadro son el final de la cámara, y
cuando queda poca dice cuánta. Al lado cuenta qué está entendiendo y, si se para, por qué.
Está siempre encima y no se mueve de su pantalla. Los clics la atraviesan salvo en ella misma. Al acercar el
cursor gotean cuatro botones: **Cámara**, **Mover ratón**, **Ajustes** y **Ocultar**. Junto al cursor
solo salen los avisos de los botones del ratón.

**En segundo plano.** Batuta tiene su icono junto al reloj. **Ocultar** quita la isla de en medio, pero las manos y lo
demás siguen funcionando; un clic en el icono la trae de vuelta. Con el botón derecho: cámara, ratón, **Arrancar con
Windows** y **Salir**, que también están en **Ajustes**. Al arrancar con Windows, la cámara empieza apagada.

Sin ninguna mano a la vista, el recuadro se esconde y la isla encoge. Si la mano se sale y no vuelve en 3 segundos, deja de marcar por
dónde se ha ido. En pausa tampoco sale el recuadro (se puede cambiar en **Ajustes**): solo, al cerrar el puño, un aro que se llena hasta seguir.

En **Ajustes** eliges hacia dónde va el scroll (dedos arriba, sube, o al revés), qué se ve en el recuadro (la cámara, atenuada, los dedos de colores, la mano en 3D o un punto), su
tamaño y qué datos quieres ver en directo. Ahí están también **Por dentro** y
**Otra pantalla**. Los ajustes se quedan abiertos hasta que los cierras.

**Carpetas en el escritorio.** Una baldosa con tus aplicaciones en pequeño. Al pasar por encima se abre y salen en grande; un clic
abre la que quieras, y al irte se recoge sola. Se crean en **Ajustes** (o con el botón derecho en el icono de junto al reloj)
y se llenan arrastrando accesos directos del escritorio o con el **+**, que enseña lo que tienes instalado. El lápiz cambia
el nombre, el color, el orden y lo que hay dentro; se mueven arrastrándolas. También se abren hablando: «abre la carpeta Juegos». Tus accesos no se tocan: se guarda una copia, así que
luego puedes quitarlos del escritorio. Están pegadas al fondo, debajo de tus ventanas, y siguen ahí al pulsar Win + D.

**Lo que gasta.** Con la cámara apagada no busca nada, y ni siquiera carga el modelo de las manos. En pausa mira 8 fotos por segundo
buscando solo el puño; sin ninguna mano, de 8 a 12, y solo si algo se ha movido. Con tu mano las mira todas. En **Por dentro → Salud** se ve en directo
el procesador y la memoria de cada parte.

**Si algo va mal**, en **Salud** queda escrito cuándo y por qué: si se ha cerrado, qué se ha caído o si la cámara ha ido a tirones. Si el motor se cae,
Batuta lo vuelve a arrancar. Está en `%APPDATA%\Batuta\sucesos.txt`, y no sale del ordenador.

**El cursor y la mano llegan al final a la vez.** Mientras la mano recorre lo que le queda de cámara, el
cursor recorre lo que le queda de pantalla, haya los monitores que haya. Despacio va algo por detrás,
para apuntar fino, y rápido por delante. Si aun así la mano se sale antes, ese lado de la pantalla se
ilumina: abre la mano, vuelve al centro y sigue. Los ajustes se guardan en `ajustes.json`.

**Lo que leo de tu mano** (en **Por dentro**) es una gráfica en directo de los últimos 12 segundos: hacia dónde apuntan los dedos y lo que
se mueve la página, lo cerca que está cada dedo del pulgar, o la garra y el volumen. Cambia sola según el gesto, y se puede parar.

**Ha fallado algo** guarda en `fallos/` el último minuto de gestos, para poder repetirlo y corregirlo:
solo los puntos de la mano y los gestos, ninguna imagen.

**Prueba guiada** (en **Por dentro**) va pidiendo cosas durante unos tres minutos: llegar a un recuadro, clics de cada
tipo, arrastrar, scroll, volumen, cambiar de pantalla o mover la mano sin querer hacer nada. El cursor se mueve de verdad,
pero los clics, el scroll y el volumen no llegan a Windows. Al acabar dice cuántos clics falsos ha habido, qué ha
confundido, cuántas veces y por dónde se ha perdido la mano, si la cámara está mal puesta y qué ajuste probar, y lo compara con la
vez anterior. F8 o Escape la cortan.

Esa prueba y **Grabar mi mano** son lo único que guarda imágenes, y solo cuando tú le das a empezar. **Grabar mi mano** va diciendo qué
hacer con los dedos durante dos minutos y guarda recortes de la mano en `grabaciones/`, para enseñar a Batuta cuándo
se tocan de verdad. Desde ahí, **Grabar solo el scroll** pide moverlo y pararlo a la voz de ya, para ajustar cuándo debe pararse. No salen del ordenador, no se suben al repositorio, y se borran desde la misma página.

Fuera de eso, la imagen no se guarda, y nunca sale del ordenador. Al cerrar la página, la cámara se apaga a los 4 s.

## En el móvil

Con la aplicación de Android (aparte, privada) se le habla o se le escribe desde cualquier sitio, y tiene a mano la
música, el volumen, la pantalla en directo, cómo está el ordenador (batería, wifi, procesador, memoria, disco), bloquear y apagar. Hace falta un servidor propio que los presente.
En **Por dentro → Móvil** se escribe su dirección y su clave de alta (una sola vez); la dirección puede llevar una ruta
(`midominio.org/batuta`) si el servidor va detrás de otro, sin dominio propio, y **Añadir un móvil** enseña un código
que el móvil lee. No hay contraseñas: cada aparato tiene su clave, y el móvil pide la huella para ver la pantalla y para
lo peligroso. Mientras hay un móvil conectado, la isla enseña un dibujo de un móvil. Desde ahí también se desvincula.

## Instalar y actualizar

`instalar/salida/Instalar Batuta.exe` la instala para tu usuario, sin permisos de administrador, en
`%LOCALAPPDATA%\Programs\Batuta`. Se quita desde Configuración → Aplicaciones. Tus ajustes van aparte, en
`%APPDATA%\Batuta`, con `sucesos.txt` (lo que ha pasado), `registros/` (lo que dijo el motor las últimas veces) y `fallos/`; al actualizar o quitarla se quedan.

**La aplicación instalada no cambia al tocar este código.** Para pasarle los cambios, y luego cerrarla y abrirla:

    powershell -ExecutionPolicy Bypass -File instalar\actualizar.ps1

Si cambian las librerías o Electron, o quieres un instalador al día, créalo otra vez:

    .venv\Scripts\python.exe instalar\empaquetar.py

**Desde el código, en otro ordenador:** hacen falta Windows 11, Python 3.13 y Node. Ejecuta `npm install` en `isla/` y
luego `iniciar.bat`, que prepara el resto la primera vez.

Para probar cambios sin instalar, `iniciar.bat` arranca el código de esta carpeta. Cierra antes la
aplicación: no pueden estar abiertas las dos. Sus ajustes son los de esta carpeta, no los de la instalada.

## Por dentro

- `volumen.py`: el volumen general de Windows, con COM.
- `motor.py`: cámara → MediaPipe → gestos → ratón, en su propio hilo.
- `ritmo.py`: cuántas fotos merece la pena mirar en cada momento, y si algo se ha movido.
- `registro.py`: el diario de lo que pasa y lo que gasta cada parte.
- `escritorio.py`: ayuda a las carpetas: pega su ventana al escritorio, saca los iconos y dice qué hay instalado. Se abre, contesta y se cierra.
- `gestos.py`: la geometría y los tiempos. Aquí se ajusta la sensibilidad (constantes de arriba).
- `contacto.py`: mira la imagen para saber si el pulgar y el corazón se tocan de verdad (clic derecho). Es una red muy
  pequeña (medio milisegundo por imagen) que corrige a MediaPipe cuando un dedo tapa a otro.
- `grabacion.py`: guarda los recortes de **Grabar mi mano** y de la prueba guiada, y `leer()` los recupera. La prueba deja además
  `sucesos.jsonl` (lo que entendió en cada momento) e `informe.json`.
- `puntero.py`: rellena el movimiento del cursor entre fotogramas (previsión + muelle).
- `cara.py`: no deja que la cara, el cuello o una sombra cuenten como mano.
- `ajustes_camara.py`: mantiene la cámara a 30 fps con poca luz.
- `aviso.py`: la etiqueta junto al cursor. Los clics la atraviesan.
- `resplandor.py`: la luz en los lados de la pantalla.
- `musica.py`: lo que suena y sus mandos. Habla con `musica/musica.exe` (`musica.cs`), que se compila solo con el
  compilador que trae Windows (`musica/construir.bat`). Si se cierra Batuta, se cierra él.
- `voz.py`: la conversación: cuándo acaba la frase, si de verdad le has llamado, las preguntas y la cuenta atrás.
- `oido.py`: el micrófono y `oido/oido.exe` (`oido.cs`), que espera «Oye Windows» con el reconocedor que trae Windows.
- `cerebro.py`: Groq. Pasa la frase a texto y elige qué hacer.
- `consultas.py`: cuántas consultas quedan, según las cabeceras de cada respuesta de Groq. Se guarda en `consultas.json`.
- `ordenes.py`: la lista cerrada de lo que se puede hacer hablando, y lo que pide permiso.
- `cifrado.py`: cifra la clave con tu usuario de Windows.
- `movil.py`: el móvil. Se conecta al servidor, enseña el código para emparejar, atiende sus órdenes y pide la huella
  para lo peligroso. Lo que recuerda (servidor y móviles) va en `movil.dat`, cifrado por Windows, que no se sube.
- `tunel.py`: el cifrado de punta a punta con el móvil (ECDH P‑256 y AES‑GCM, con las dos claves firmando). El servidor
  de en medio solo pasa bytes.
- `pantalla.py`: la captura y la pantalla en directo que se mandan al móvil, y si Windows está bloqueado.
- `equipo.py`: batería, red, procesador, memoria, disco y programa de delante, para el móvil. Nunca el título de las ventanas.
- `colocar.py`: minimiza, maximiza, enseña y cambia de pantalla las ventanas.
- `mando.py`: lo que se maneja desde el móvil: clics, arrastrar, la rueda y escribir.
- `brillo.py`: el brillo de las pantallas, por WMI (portátil) y DDC/CI (monitores).
- `raton.py`: mueve el ratón de Windows, en todos los monitores.
- `batuta.py`: servidor local de la página. Solo acepta conexiones de esta página en este equipo.
- `isla/`: la ventana flotante (Electron + React). `principal.js` es la ventana. Lo que se ve: `isla.jsx`, con
  `liquido.jsx` (el fondo de gotas), `vista.jsx` (el recuadro), `musica.jsx` (la tarjeta de la música), `voz.jsx` (la conversación) y `ajustes.jsx`. `carpetas.js` y `carpetas.jsx` son las carpetas del escritorio, y `sucesos.js`, su parte del diario. Tras cambiar un `.jsx`, ejecuta `construir.bat`. Si falta `node_modules`, `npm install` en esa carpeta.
- `web/`: el visor. `paginas.js` lleva las seis páginas (lo que no se ve, ni se dibuja ni se pide), `ajustes.js` los dibujos de los ajustes y `salud.js` lo que gasta. `mano.js` dibuja la mano real en 3D, sin ningún modelo: huesos con carne alrededor. `grafica.js`, la gráfica, `habla.js`, la parte de la voz, y `telefono.js`, la del móvil. `prueba.js` es la prueba guiada, e `informe.js` saca sus números y consejos.
- `instalar/`: `empaquetar.py` junta Python, librerías y ventana en una carpeta; `batuta.nsi` es el instalador;
  `icono.py` dibuja el icono y `rotular.cjs` se lo pone al programa. Usa `resedit`, y NSIS de la caché de electron-builder.
- `pruebas.py`: pruebas de los gestos y de la voz, sin cámara ni micrófono (`.venv\Scripts\python.exe pruebas.py`).
- `herramientas/entrenar.py`: enseña a `contacto.py` con lo grabado en **Grabar mi mano** y lo examina con una grabación
  que no ha visto. Guarda `modelos/contacto.npz`, que no se sube: es de tu mano. Sin él, Batuta funciona igual, pero
  sin esa ayuda.
- `herramientas/banco.py`: una mano simulada hace cada gesto en 60 posiciones, y cada uno justo después de otro, y
  dice cuántas veces sale bien. Pásalo antes y después de tocar `gestos.py`: `banco.py todo -r 4`. Con `--manos 100`
  usa otras manos: si solo mejora con las de siempre, no ha mejorado.

## Plan

1. Manos. **Hecho.**
2. Isla flotante y aplicación instalable. **Hecho.**
3. Música: carátula y mandos en la isla. **Hecho.** Buscar canciones y listas por su nombre necesita la API de
   Spotify con tu cuenta.
4. Voz, acciones básicas y preguntas a la IA. **Hecho.**
5. Spotify con tu cuenta (canciones y listas por su nombre), dictar y más gestos.
6. Desde el móvil, fuera de casa. Sin abrir puertos: el ordenador y el móvil se conectan los dos al servidor. La
   aplicación de Android y el servidor están en un repositorio privado aparte.
   - Primero, órdenes habladas o escritas, con la respuesta y una captura de la pantalla. **Hecho** (falta probarlo
     con el servidor de verdad).
   - Después, ver la pantalla en directo y manejarla con el dedo. **Hecho**: hasta 15 vistas por segundo; la primera
     entera y después solo los trozos que cambian, con la calidad ajustada a la red, por el mismo túnel cifrado; se elige qué monitor; manejar (clic, botón derecho, arrastrar, rueda y
     escribir) pide su propia huella (`mando.py`).
   - Seguridad: emparejar el móvil con un código en la pantalla, cifrado de extremo a extremo (el servidor no
     puede leer ni inventar órdenes), poder desvincularlo, y aviso en la isla mientras esté conectado.
   - Límites: el ordenador tiene que estar encendido y sin suspender, y Windows no deja ver desde una aplicación
     normal la pantalla de bloqueo ni los avisos de administrador.

## Cosas aprendidas

- **«Oye Windows» sin modelos aparte.** El reconocedor clásico de Windows, con dos frases fijas y el dictado para que lo
  demás tenga dónde encajar, reconoció 24 de 24 llamadas con tres voces sintéticas de España y saltó una vez en 120
  frases parecidas («Hoy instalé Windows…»). Con un vídeo hablando por detrás baja a algo más de la mitad. Con dos
  palabras ya dichas y seguridad de 0,6 se sabe que te llaman sin esperar al final, y la isla lo enseña ya. Gasta un 1 %
  de un núcleo y unos 100 MB. Groq vuelve a comprobar que la frase empieza así; si no, se tira.
- **A oscuras se perdía la mano.** En una grabación con poca luz se veía el 70 % del tiempo, y ahora el 90 %. Lo que más
  pesaba: al pasar de buscar dos manos a seguir una se empezaba de cero, y en frío a oscuras MediaPipe no la encuentra.
  Ahora el buscador de antes sigue de guardia hasta que el nuevo la tiene. Además, la imagen se reduce a la mitad
  promediando, que quita el grano, y una mano que ya se sabía de verdad no tiene que volver a demostrarlo.
- **El corazón tapado.** En dos grabaciones, con el pulgar y el corazón pegados, MediaPipe los veía juntos el 60 % de
  las veces y la red que mira la imagen, en torno al 90 %, siempre con la grabación que no había visto. En
  clics, que es lo que importa, la mejora es pequeña y con tan pocas grabaciones aún no es segura. Con el
  índice MediaPipe ya acierta más que ella, así que ahí no opina. Pasarle la imagen más clara, con más contraste,
  girada o ampliada no mejora nada.
- **Ocultar sin `hide()`.** En una ventana de Electron que no coge el foco, tras `hide()` y volver a mostrarla se queda
  escondida la pieza que recibe el ratón (`Chrome_RenderWidgetHostHWND`), y Windows se come todos los clics. Los
  botones se iluminaban, pero no respondían. Ahora se vuelve transparente.
- **Dedos tapados.** Cuando un dedo tapa a otro, MediaPipe se inventa dónde está el que no ve. Para
  elegir el dedo de una pinza se mira también cuál está doblado, y se puede rectificar al momento. De
  lado falla más: la etiqueta avisa.
- **Cara con poca luz.** Con la luz de una habitación de verdad, el detector de fábrica acertó 0 de 31 imágenes; con
  contraste por zonas (CLAHE), 22 de frente y 25 de perfil.
- **Mano real.** Dibujada sobre los puntos de la cámara salía deformada. Ahora las proporciones son
  fijas (arriba de `mano.js`) y la cámara solo da los ángulos, con los topes de una mano de verdad.
- **Movimientos imposibles.** La cámara a veces ve la palma al revés, cambia izquierda por derecha o se inventa los
  dedos tapados, y la mano 3D daba saltos. Ahora recuerda la postura (`Postura`, en `mano.js`): los dedos que no se
  ven giran con la palma en vez de moverse solos, cada articulación tiene su tope, y nada va más rápido
  que una mano de verdad. Girando 180° con los dedos quietos en simulación, el error típico baja de 17° a 11° y el
  peor tirón, de 57 a 16 radianes por segundo. Cerrar el puño deprisa no se retrasa.
- **Medidas en 3D, no.** Los puntos en metros de MediaPipe ven el puño a medio abrir.
- **Dedos cerrados que parecen separados.** La cámara ve bien si dos puntas se tocan de lado a lado, pero la
  profundidad se la inventa: en una grabación real los dejaba a 0,6 palmas. Para detectar la pinza, la
  profundidad cuenta la mitad; en la mano 3D, el dedo se curva y el pulgar va a buscarlo hasta cerrar el círculo.
- **Clics sin mover el cursor.** El cursor sigue los nudillos, no la punta del índice, que baja al
  pinchar. Al cerrarse la pinza vuelve además a donde estaba cuando los dedos empezaron a juntarse.
- **Nada se selecciona por error.** El botón no se pulsa hasta que pasa la espera para arrastrar; un
  clic normal se da entero al separar los dedos.
- **Scroll sin clics.** Durante el scroll y 0,35 s después no hay clics, porque al cambiar de gesto los
  dedos rozan el pulgar.
- **Cámara rápida.** De fábrica, con poca luz la cámara baja a unas 8 fotos por segundo y Windows
  las repite hasta 30, así que los fps que anuncia engañan. `ajustes_camara.py` le quita ese permiso
  y sube la gamma para compensar: unas 28 reales con la misma claridad. Al apagar vuelve a los
  valores de fábrica. Si algo mata Batuta de golpe, quedan puestos hasta la próxima vez que se apague.
- **Cursor fluido.** En simulación a 30 fps, los tirones bajan unas 40 veces a cambio de unos 16 ms
  más de retraso (suavidad al 50 %). Con menos fotogramas, el retraso crece.
- **Quedarse sin cámara.** Antes el cursor multiplicaba el movimiento por un número fijo, así que nada
  hacía coincidir el final de la cámara con el de la pantalla. Simulando a una persona que va a sitios
  al azar, había que recolocar la mano 1 vez por minuto con dos pantallas, y hasta 4 cerca de la cámara; ahora, ninguna. A
  cambio se tarda algo más en llegar a cada sitio si la mano está a distancia normal (1,05 → 1,36 s).
- **El final de abajo.** Con datos de una mano real: para bajar del todo, la punta del dedo y la muñeca
  se salían de la imagen y dejaba de apuntar. Ahora el final llega con la mano entera dentro. Simulando
  bordes y esquinas con sus puntos, abajo se perdía el 42 % de las veces; ahora, ninguna.
- **El pulgar al apuntar** descansa cerca del índice: pararse por eso congelaba el cursor una cuarta
  parte del tiempo. Solo se para si el pulgar se está acercando deprisa.
- **Dedos fuera de la imagen.** MediaPipe se los inventa, y de ahí salió un clic falso. Con ellos fuera no
  empieza ninguno.
- **Scroll con dos dedos.** Es una palanca, y lo que cuenta es hacia dónde apuntan: lo que suben o bajan las puntas
  respecto a sus nudillos. Antes contaba lo altas que estaban en la imagen, y mover la mano o volver a la postura
  también desplazaba la página; hubo que distinguirlo por la velocidad, y nunca fue cómodo. Apuntar tiene un centro natural,
  hacia la pantalla. Al volver frena en cuanto empiezas, y si te pasas un poco no va al revés. Al bajar los dedos el pulgar
  queda cerca, así que ahí no cuenta como ir a hacer clic. Con la muñeca doblada la palma se ve encogida, y por eso se
  divide por ella o por su ancho, lo que sea mayor. Al cerrar el puño las puntas también caen, pero
  entonces los dedos se doblan. Que un dedo esté recto se mide con sus
  propios huesos, en metros: así se distingue aunque apunte a la cámara.
- **La isla líquida.** Todo el fondo se pinta en una capa con un filtro (desenfoque y mucho contraste en
  la transparencia). Para soltarse, dos formas necesitan 14 píxeles de separación.
- **La gota del borde.** Minimizada, un trozo invisible del marco de la pantalla está en la misma capa líquida: por eso
  se funde con él, y al bajar se estira hasta soltarse. La capa mide solo lo que haga falta.
- **La carátula** llega algo después que el título, así que se mira durante unos segundos. Spotify a veces la da con
  franjas y su logo: se recortan.
- **La imagen solo se prepara si alguien la mira**: grande para el visor y pequeña para la isla.
- **Ratón encima de la isla.** Electron no avisa bien en una ventana que se atraviesa: se mira dónde
  está el cursor 16 veces por segundo.
- **La ruedecita del volumen.** La primera versión pedía juntar las cinco puntas y costaba agarrarla. Lo que distingue a una garra es que
  todos los dedos están a medio doblar: en los demás gestos siempre hay alguno estirado del todo o metido en la palma. Así vale desde las
  puntas juntas hasta la mano bastante abierta: en el banco, de 62 a 93 % con los demás gestos igual. Al soltarla la muñeca vuelve a su
  sitio y se llevaba hasta un 30 % del volumen: por eso al abrir la mano se recupera el nivel de justo antes. El giro se mide con los seis puntos rígidos de la palma, en 3D, y
  no hace nada hasta los 9 grados. En tres grabaciones reales de otros gestos (6.400 fotos) no se activa nunca.
- **Solo una mano.** Con luz, MediaPipe dice la mano que no es en 1 foto de 4.400; a oscuras, en una de cada cincuenta y hasta diez
  seguidas. Por eso una foto suelta ni da el sitio ni lo quita. Con la suya localizada ya no se busca otra: un 20 % menos de trabajo.
- **Dos manos.** Buscar dos tarda casi el doble que una. La segunda solo se busca cuando la que manda no
  está haciendo nada o se ha perdido. Se reconoce a la de antes por dónde estaba y por si es la
  izquierda o la derecha (`Turno`, en `gestos.py`). Antes, un cambio de mano movía el cursor 4000 px.
- **Clic derecho.** En simulación sale a los 0,13 s de juntar los dedos (antes 0,43 con la mano abierta)
  y en 3000 cambios de gesto simulados no se escapó ninguno. Si no está claro qué dedo es, espera más.
- **El ángulo de la mano.** Con la mano girada, dos dedos que se tocan se ven tan separados como el pulgar descansando:
  ninguna distancia fija sirve. Lo que los distingue es el movimiento, así que si se cierran de golpe cuenta desde más lejos.
- **Que un gesto no tape a otro.** Doblar anular y meñique con el pulgar puede ser un clic de rueda o el comienzo de un
  scroll: si la mano se vuelve a abrir enseguida es un clic, y si no, scroll. Si al cerrar el puño el pulgar roza un dedo, esa
  pinza se anula. Si un dedo asoma dentro del puño, sigue siendo un puño.
- **Antes y después, en el banco** (manos que no se usaron para ajustar): clic 91 → 100 %, doble 82 → 99, rueda 87 → 96, pausa
  86 → 100, scroll 0 → 97. El derecho se queda en 95: falla al salirse un dedo de la imagen. Es una simulación, no una mano real.
- **Soltar al arrastrar.** En una grabación real el pulgar descansa a 0,41 del índice, así que exigir más separación para
  no soltar por error hacía que no soltara nunca. Se mira cuánto se separan los dedos de como iban. Con los dedos poco
  separados, en el banco (`soltar`), de 67 a 96 %.
- MediaPipe 1.5 no anuncia soporte para Python 3.15: se usa el 3.13.
- Windows no deja controlar ventanas abiertas como administrador.
