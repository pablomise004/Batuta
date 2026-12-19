// La ventana flotante: transparente, siempre encima y sin robar el foco.
// Lo que se ve dentro lo sirve Batuta en /web/isla.html; aquí solo está la ventana.
const { app, BrowserWindow, dialog, ipcMain, screen, shell } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const BATUTA = "http://localhost:8777";
const ANCHO = 600, ALTO = 720; // hueco de sobra para que la isla crezca dentro
const SIN_BATUTA = 6000; // si Batuta no contesta en este tiempo, la ventana se cierra

// Instalada, esta ventana es la aplicación y arranca ella el motor. Si no, la abre batuta.py.
const INSTALADA = app.isPackaged;
const DATOS = INSTALADA ? path.join(app.getPath("appData"), "Batuta") : path.join(__dirname, ".datos");
app.setPath("userData", DATOS);

let ventana;
let visto = Date.now() + (INSTALADA ? 40000 : 0); // el motor tarda unos segundos en estar listo

if (!app.requestSingleInstanceLock()) app.exit();
// Al volver a abrir Batuta cuando ya está en marcha, la isla salta para que veas dónde está
app.on("second-instance", () => ventana?.webContents.send("saludo"));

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
  setInterval(() => {
    if (ventana.isDestroyed()) return;
    mirarCursor();
    if (Date.now() - visto > SIN_BATUTA) app.quit();
  }, 60);
  for (const suceso of ["display-added", "display-removed", "display-metrics-changed"]) screen.on(suceso, recolocar);
});
app.on("window-all-closed", () => app.quit());

ipcMain.on("medida", (_, ancho, alto) => (medida = { ancho: +ancho || 0, alto: +alto || 0 }));
ipcMain.on("latido", () => (visto = Math.max(visto, Date.now())));
ipcMain.on("lista", recolocar);
ipcMain.on("otra-pantalla", cambiarPantalla);
ipcMain.on("visor", () => shell.openExternal(BATUTA));
