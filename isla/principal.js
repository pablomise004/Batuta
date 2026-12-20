// La ventana flotante: transparente, siempre encima y sin robar el foco.
// Lo que se ve dentro lo sirve Batuta en /web/isla.html; aquí solo está la ventana.
const { app, BrowserWindow, dialog, ipcMain, Menu, nativeTheme, screen, shell, Tray } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const BATUTA = "http://localhost:8777";
const ANCHO = 600, ALTO = 830; // hueco de sobra para que la isla crezca dentro
const SIN_BATUTA = 6000; // si Batuta no contesta en este tiempo, la ventana se cierra

// Instalada, esta ventana es la aplicación y arranca ella el motor. Si no, la abre batuta.py.
const INSTALADA = app.isPackaged;
const DATOS = INSTALADA ? path.join(app.getPath("appData"), "Batuta") : path.join(__dirname, ".datos");
app.setPath("userData", DATOS);
app.setAppUserModelId("Batuta"); // el nombre que sale en las notificaciones

let ventana;
let visto = Date.now() + (INSTALADA ? 120000 : 0); // el motor tarda unos segundos en estar listo, y más con el ordenador recién encendido

if (!app.requestSingleInstanceLock()) app.exit();
// Al volver a abrir Batuta cuando ya está en marcha, la isla salta para que veas dónde está
app.on("second-instance", () => (oculta ? mostrar() : ventana?.webContents.send("saludo")));

function arrancarMotor() {
  fs.mkdirSync(DATOS, { recursive: true });
  const registro = path.join(DATOS, "registro.txt");
  const carpeta = path.join(process.resourcesPath, "motor");
  const salida = fs.openSync(registro, "w");
  const motor = spawn(path.join(carpeta, "python", "python.exe"), ["-X", "utf8", path.join(carpeta, "codigo", "batuta.py"), "--desde-app"], {
    cwd: DATOS, windowsHide: true, stdio: ["pipe", salida, salida],
    env: { ...process.env, BATUTA_DATOS: DATOS, PYTHONDONTWRITEBYTECODE: "1" },
  });
  // Al irse la aplicación, por lo que sea, se cierra esta entrada y el motor apaga la cámara y acaba
  motor.on("error", (e) => avisarFallo(e.message));
  motor.on("exit", (codigo) => (codigo ? avisarFallo(fs.readFileSync(registro, "utf8").trim().split("\n").slice(-4).join("\n")) : app.quit()));
}

function avisarFallo(motivo) {
  ventana?.hide();
  dialog.showErrorBox("Batuta no ha podido arrancar", `${motivo}\n\nEl detalle está en ${path.join(DATOS, "registro.txt")}`);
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
  ventana.on("closed", () => app.quit());
  cargar();
}

const cargar = () => !ventana.isDestroyed() && ventana.loadURL(`${BATUTA}/web/isla.html`);

function recolocar() {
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
function mirarCursor() {
  if (oculta && !asomada) return;
  const p = screen.getCursorScreenPoint();
  const v = ventana.getBounds();
  const dentro = Math.abs(p.x - (v.x + v.width / 2)) <= medida.ancho / 2 && p.y >= v.y && p.y <= v.y + medida.alto;
  if (dentro === encima) return;
  encima = dentro;
  ventana.setIgnoreMouseEvents(!dentro);
  ventana.webContents.send("encima", dentro);
}

app.whenReady().then(() => {
  if (!app.hasSingleInstanceLock()) return;
  if (INSTALADA) arrancarMotor();
  crear();
  crearBandeja();
  let tic = Date.now();
  setInterval(() => {
    if (ventana.isDestroyed()) return;
    const ahora = Date.now();
    if (ahora - tic > 3000) visto = ahora + 20000; // el ordenador ha estado suspendido: hay que dar tiempo a todos
    tic = ahora;
    mirarCursor();
    if (Date.now() - visto > SIN_BATUTA) app.quit();
  }, 60);
  for (const suceso of ["display-added", "display-removed", "display-metrics-changed"]) screen.on(suceso, recolocar);
});
app.on("window-all-closed", () => app.quit());

ipcMain.on("medida", (_, ancho, alto) => (medida = { ancho: +ancho || 0, alto: +alto || 0 }));
ipcMain.on("latido", () => (visto = Math.max(visto, Date.now())));
ipcMain.on("lista", () => {
  recolocar();
  ventana.webContents.send("oculta", oculta);
  if (INSTALADA) ventana.webContents.send("arranque", arranca());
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
