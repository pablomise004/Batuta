// La ventana flotante: transparente, siempre encima y sin robar el foco.
// Lo que se ve dentro lo sirve Batuta en /web/isla.html; aquí solo está la ventana.
const { app, BrowserWindow, crashReporter, dialog, ipcMain, Menu, nativeTheme, net, powerMonitor, screen, shell, Tray } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const BATUTA = `http://localhost:${process.env.BATUTA_PUERTO || 8777}`; // otro, solo para probar sin tocar la instalada
const ANCHO = 600, ALTO = 830; // hueco de sobra para que la isla crezca dentro
const SIN_BATUTA = 8000; // sin noticias en este tiempo, se mira qué pasa

// Instalada, esta ventana es la aplicación y arranca ella el motor. Si no, la abre batuta.py.
const INSTALADA = app.isPackaged;
const DATOS = INSTALADA ? path.join(app.getPath("appData"), "Batuta") : path.join(__dirname, ".datos");
app.setPath("userData", DATOS);
app.setAppUserModelId("Batuta"); // el nombre que sale en las notificaciones

const { anotar, ...diario } = require("./sucesos.js")(DATOS);
crashReporter.start({ uploadToServer: false }); // si se cae la ventana, el porqué se guarda aquí; no sale del ordenador
process.on("uncaughtException", (e) => anotar(`Error en la ventana: ${e.stack ?? e}`, "fallo"));
process.on("unhandledRejection", (e) => anotar(`Error en la ventana: ${e?.stack ?? e}`, "fallo"));

const MOTOR = path.join(process.resourcesPath, "motor");
const carpetas = require("./carpetas.js")({
  datos: DATOS, web: BATUTA, anotar,
  python: INSTALADA ? path.join(MOTOR, "python", "python.exe") : path.join(__dirname, "..", ".venv", "Scripts", "python.exe"),
  ayudante: INSTALADA ? path.join(MOTOR, "codigo", "escritorio.py") : path.join(__dirname, "..", "escritorio.py"),
});

let ventana;
let cierre = null; // por qué se está cerrando, si se está cerrando
let visto = Date.now() + (INSTALADA ? 120000 : 0); // el motor tarda unos segundos en estar listo, y más con el ordenador recién encendido

if (!app.requestSingleInstanceLock()) app.exit();
// Al volver a abrir Batuta cuando ya está en marcha, la isla salta para que veas dónde está
app.on("second-instance", () => (oculta ? mostrar() : ventana?.webContents.send("saludo")));

let motor = null, arrancado = 0;
const caidas = []; // cuándo se ha caído el motor

function arrancarMotor() {
  const registro = diario.registroNuevo();
  const salida = fs.openSync(registro, "w");
  arrancado = Date.now();
  motor = spawn(path.join(MOTOR, "python", "python.exe"), ["-X", "utf8", path.join(MOTOR, "codigo", "batuta.py"), "--desde-app"], {
    cwd: DATOS, windowsHide: true, stdio: ["pipe", salida, salida],
    env: { ...process.env, BATUTA_DATOS: DATOS, PYTHONDONTWRITEBYTECODE: "1" },
  });
  // Al irse la aplicación, por lo que sea, se cierra esta entrada y el motor apaga la cámara y acaba
  motor.on("error", (e) => avisarFallo(e.message));
  motor.on("exit", (codigo) => {
    fs.closeSync(salida);
    motor = null;
    if (!codigo || cierre) return cerrarse(cierre ?? "lo has pedido");
    const final = diario.final(registro);
    anotar(`Se ha caído el motor a los ${Math.round((Date.now() - arrancado) / 1000)} s (0x${(codigo >>> 0).toString(16)}): ${final || "sin más datos"}`, "fallo");
    // Una caída suelta no te deja sin Batuta: vuelve sola. Si no deja de caerse, algo va mal de verdad
    caidas.push(Date.now());
    if (caidas.filter((t) => Date.now() - t < 600000).length > 3) return avisarFallo(final);
    visto = Date.now() + 60000;
    setTimeout(arrancarMotor, 1000);
  });
}

function cerrarse(motivo) {
  cierre = motivo;
  app.quit();
}

/** No hay noticias: o se ha quedado colgada la página de la isla, o el motor. Se arregla lo que sea, sin cerrar. */
let mudo = 0;
async function averiguar() {
  visto = Date.now(); // otra oportunidad antes de volver a mirar
  if (!INSTALADA) return cerrarse("se ha ido el motor");
  const contesta = await net.fetch(`${BATUTA}/web/isla.html`, { signal: AbortSignal.timeout(5000) }).then((r) => r.ok, () => false);
  if (cierre) return;
  mudo = contesta ? 0 : mudo + 1;
  if (contesta) {
    anotar("La isla ha dejado de contestar: se vuelve a cargar", "fallo");
    cargar();
  } else if (mudo > 2 && motor) {
    anotar("El motor ha dejado de contestar: se vuelve a arrancar", "fallo");
    mudo = 0;
    motor.kill();
  }
}

function avisarFallo(motivo) {
  ventana?.hide();
  dialog.showErrorBox("Batuta no ha podido arrancar", `${motivo}\n\nEl detalle está en ${path.join(DATOS, "registro.txt")}`);
  diario.cerrar("no se podía seguir");
  app.exit(1);
}

// ── Junto al reloj: con la isla oculta, Batuta sigue funcionando ──

const RECUERDO = path.join(DATOS, "segundo-plano.json");
let recuerdo = { oculta: false, avisado: false };
try { recuerdo = { ...recuerdo, ...JSON.parse(fs.readFileSync(RECUERDO, "utf8")) }; } catch {} // la primera vez no está
// Con Windows arranca como la dejaste. Si la abres tú, es para verla
const CON_WINDOWS = "--con-windows";
let oculta = recuerdo.oculta && process.argv.includes(CON_WINDOWS);
let bandeja, escondiendo;
let asomada = false; // te está escuchando o contestando
let estado = { camara: "desconectada", raton: false };

const recordar = (nuevo) => fs.writeFile(RECUERDO, JSON.stringify(Object.assign(recuerdo, nuevo)), () => {});

function mostrar() {
  if (!ventana || ventana.isDestroyed()) return;
  clearTimeout(escondiendo);
  oculta = false;
  recordar({ oculta });
  ventana.setOpacity(1);
  ventana.webContents.send("oculta", false);
  pintarBandeja();
}

function ocultar() {
  if (!bandeja || oculta) return; // sin el icono no habría forma de volver
  oculta = true;
  ventana.webContents.send("oculta", true);
  asomada = false;
  ventana.setIgnoreMouseEvents(true);
  encima = false;
  // Transparente, sin `hide()`: al volver a mostrarla, la ventana se comía todos los clics
  escondiendo = setTimeout(() => ventana.isDestroyed() || ventana.setOpacity(0), 260); // lo que tarda en subir
  if (!recuerdo.avisado) bandeja.displayBalloon({ title: "Batuta sigue aquí", content: "Pulsa su icono, junto al reloj, para volver a ver la isla.", iconType: "none" });
  recordar({ oculta, avisado: true });
  pintarBandeja();
}

/** Al hablar con ella sale aunque esté oculta, y al acabar se vuelve a ir. */
function asomar(si) {
  if (asomada === si) return;
  asomada = si;
  if (!oculta || ventana.isDestroyed()) return;
  clearTimeout(escondiendo);
  if (si) return void ventana.setOpacity(1);
  ventana.setIgnoreMouseEvents(true);
  encima = false;
  escondiendo = setTimeout(() => ventana.isDestroyed() || ventana.setOpacity(0), 260);
}

// Solo tiene sentido con la aplicación instalada: si no, arrancaría Electron a secas
const ARRANQUE = { name: "Batuta", path: process.execPath, args: [CON_WINDOWS] };
const arranca = () => INSTALADA && app.getLoginItemSettings(ARRANQUE).executableWillLaunchAtLogin; // `openAtLogin` falla si hay argumentos
function ponerArranque(si) {
  if (!INSTALADA) return;
  app.setLoginItemSettings({ ...ARRANQUE, openAtLogin: si, enabled: si });
  ventana.webContents.send("arranque", arranca());
  pintarBandeja();
}

function salir() {
  ventana.webContents.send("orden", { cerrar: true });
  cierre = "lo has pedido";
  setTimeout(() => app.quit(), 1500); // si el motor no contesta, se cierra igual
}

function pintarBandeja() {
  if (!bandeja || bandeja.isDestroyed()) return;
  const encendida = estado.camara === "encendida", lista = encendida || estado.camara === "apagada" || estado.camara === "error";
  const ordena = (orden) => () => ventana.webContents.send("orden", orden);
  bandeja.setToolTip(`Batuta: ${!encendida ? "cámara apagada" : estado.raton ? "moviendo el ratón" : "cámara encendida"}`);
  bandeja.setContextMenu(Menu.buildFromTemplate([
    { label: oculta ? "Mostrar la isla" : "Ocultar la isla", click: oculta ? mostrar : ocultar },
    { type: "separator" },
    { label: "Cámara", type: "checkbox", checked: encendida, enabled: lista, click: ordena({ camara: !encendida }) },
    { label: "Mover mi ratón", type: "checkbox", checked: !!estado.raton, enabled: encendida, click: ordena({ raton: !estado.raton }) },
    { type: "separator" },
    ...(carpetas.cuantas ? [{ label: "Carpetas en el escritorio", type: "checkbox", checked: carpetas.si, click: () => carpetas.poner(!carpetas.si) }] : []),
    { label: "Nueva carpeta en el escritorio", click: carpetas.nueva },
    { type: "separator" },
    ...(INSTALADA ? [{ label: "Arrancar con Windows", type: "checkbox", checked: arranca(), click: () => ponerArranque(!arranca()) }] : []),
    { label: "Salir", click: salir },
  ]));
}

function crearBandeja() {
  nativeTheme.themeSource = "dark"; // el menú, como la isla
  bandeja = new Tray(path.join(__dirname, "bandeja.ico"));
  bandeja.on("click", () => (oculta ? mostrar() : ocultar()));
  pintarBandeja();
}

// Se queda quieta en una pantalla: la principal, o la que elijas con su botón
const GUARDADA = path.join(DATOS, "pantalla.json");
let elegida = null;
try { elegida = JSON.parse(fs.readFileSync(GUARDADA, "utf8")); } catch {} // aún no has elegido

function pantallaSuya() {
  return screen.getAllDisplays().find((d) => d.id === elegida) ?? screen.getPrimaryDisplay();
}

const sitio = ({ workArea: a }) => ({ x: Math.round(a.x + (a.width - ANCHO) / 2), y: a.y, width: ANCHO, height: ALTO });

function crear() {
  ventana = new BrowserWindow({
    ...sitio(pantallaSuya()),
    frame: false, transparent: true, resizable: false, hasShadow: false, show: false,
    skipTaskbar: true, focusable: false, alwaysOnTop: true, title: "Batuta",
    webPreferences: {
      preload: path.join(__dirname, "puente.js"),
      contextIsolation: true, sandbox: true, backgroundThrottling: false,
    },
  });
  ventana.setAlwaysOnTop(true, "screen-saver");
  ventana.setIgnoreMouseEvents(true); // los clics la atraviesan salvo en la isla (ver `mirarCursor`)
  if (oculta) ventana.setOpacity(0);
  ventana.once("ready-to-show", () => ventana.showInactive());
  ventana.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  ventana.webContents.on("will-navigate", (e) => e.preventDefault());
  ventana.webContents.on("did-fail-load", () => setTimeout(cargar, 300)); // Batuta aún está arrancando
  ventana.webContents.on("render-process-gone", (_, { reason, exitCode }) => {
    if (cierre) return;
    anotar(`Se ha caído la isla (${reason}, ${exitCode}): se vuelve a cargar`, "fallo");
    setTimeout(cargar, 500);
  });
  ventana.on("unresponsive", () => anotar("La isla no responde", "fallo"));
  ventana.on("responsive", () => anotar("La isla vuelve a responder"));
  ventana.on("closed", () => cerrarse(cierre ?? "se ha cerrado la ventana"));
  cargar();
}

const cargar = () => !ventana.isDestroyed() && ventana.loadURL(`${BATUTA}/web/isla.html`);

function recolocar() {
  carpetas.recolocar();
  if (ventana.isDestroyed()) return;
  ventana.setBounds(sitio(pantallaSuya()));
  ventana.webContents.send("pantallas", screen.getAllDisplays().length);
}

function cambiarPantalla() {
  const todas = screen.getAllDisplays();
  const i = todas.findIndex((d) => d.id === pantallaSuya().id);
  elegida = todas[(i + 1) % todas.length].id;
  fs.writeFile(GUARDADA, JSON.stringify(elegida), () => {});
  ventana.webContents.send("mudanza", false);
  setTimeout(() => {
    recolocar();
    ventana.webContents.send("mudanza", true);
  }, 130);
}

// Con una ventana que se atraviesa no llegan avisos del ratón: se mira dónde está el cursor
let medida = { ancho: 0, alto: 0 };
let encima = false;
let cursor = { x: NaN, y: NaN };
function mirarCursor() {
  const p = screen.getCursorScreenPoint();
  carpetas.cursor(p);
  if (oculta && !asomada) return;
  if (p.x === cursor.x && p.y === cursor.y && medida === cursor.medida) return;
  cursor = { ...p, medida };
  const v = ventana.getBounds();
  const dentro = Math.abs(p.x - (v.x + v.width / 2)) <= medida.ancho / 2 && p.y >= v.y && p.y <= v.y + medida.alto;
  if (dentro === encima) return;
  encima = dentro;
  ventana.setIgnoreMouseEvents(!dentro);
  ventana.webContents.send("encima", dentro);
}

app.whenReady().then(() => {
  if (!app.hasSingleInstanceLock()) return;
  diario.abrir(app.getVersion());
  if (INSTALADA) arrancarMotor();
  crear();
  crearBandeja();
  carpetas.alCambiar(contarCarpetas);
  carpetas.empezar();
  let tic = Date.now();
  setInterval(() => {
    if (ventana.isDestroyed()) return;
    const ahora = Date.now();
    if (ahora - tic > 3000) {
      visto = ahora + 20000; // el ordenador ha estado suspendido o ahogado: hay que dar tiempo a todos
      anotar(`Batuta ha estado parada ${Math.round((ahora - tic) / 1000)} s: suspensión, u ordenador muy cargado`);
    }
    tic = ahora;
    mirarCursor();
    if (!cierre && ahora - visto > SIN_BATUTA) averiguar();
  }, 60);
  setInterval(diario.sigue, 60000);
  powerMonitor.on("suspend", () => anotar("El ordenador se suspende"));
  powerMonitor.on("resume", () => anotar("El ordenador vuelve"));
  powerMonitor.on("shutdown", () => (cierre ??= "se apaga el ordenador"));
  for (const suceso of ["display-added", "display-removed", "display-metrics-changed"]) screen.on(suceso, recolocar);
});
app.on("child-process-gone", (_, { type, reason, exitCode }) => reason !== "clean-exit" && !cierre && anotar(`Se ha caído una parte de la ventana: ${type} (${reason}, ${exitCode})`, "fallo"));
app.on("window-all-closed", () => cerrarse(cierre ?? "se ha cerrado la ventana"));
app.on("before-quit", () => carpetas.cerrar());
app.on("will-quit", () => diario.cerrar(cierre ?? "lo ha pedido Windows"));

const contarCarpetas = () => {
  pintarBandeja();
  if (!ventana.isDestroyed()) ventana.webContents.send("carpetas", { si: carpetas.si, cuantas: carpetas.cuantas });
};
ipcMain.on("carpetas", (evento, que) => {
  if (evento.sender !== ventana.webContents) return;
  if (typeof que === "boolean") carpetas.poner(que);
  else if (que === "nueva") carpetas.nueva();
  else carpetas.llamar(String(que));
});

ipcMain.on("medida", (_, ancho, alto) => (medida = { ancho: +ancho || 0, alto: +alto || 0 }));
ipcMain.on("latido", () => (visto = Math.max(visto, Date.now())));
ipcMain.on("lista", () => {
  recolocar();
  ventana.webContents.send("oculta", oculta);
  if (INSTALADA) ventana.webContents.send("arranque", arranca());
  contarCarpetas();
});
ipcMain.on("ocultar", ocultar);
ipcMain.on("arrancar", (_, si) => ponerArranque(si === true));
ipcMain.on("estado", (_, camara, raton) => {
  estado = { camara, raton };
  pintarBandeja();
});
ipcMain.on("otra-pantalla", cambiarPantalla);
ipcMain.on("visor", () => shell.openExternal(BATUTA));
ipcMain.on("clave", () => shell.openExternal(`${BATUTA}/#voz`));
ipcMain.on("telefono", () => shell.openExternal(`${BATUTA}/#movil`));
ipcMain.on("asomar", (_, si) => asomar(si === true));
