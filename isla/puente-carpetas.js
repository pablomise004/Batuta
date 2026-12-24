// Lo único que la página de las carpetas puede pedirle a la ventana
const { contextBridge, ipcRenderer, webUtils } = require("electron");

const pedir = (que) => (...datos) => ipcRenderer.send(`carpetas:${que}`, ...datos);
const oir = (que) => (aviso) => ipcRenderer.on(que, (_, ...datos) => aviso(...datos));

contextBridge.exposeInMainWorld("escritorio", {
  lista: pedir("lista"),
  zonas: pedir("zonas"),
  agarrar: pedir("agarrar"),
  recogida: pedir("recogida"),
  teclado: pedir("teclado"),
  abrir: pedir("abrir"),
  cambiar: pedir("cambiar"),
  quitar: pedir("quitar"),
  app: pedir("app"),
  programas: pedir("programas"),
  otraPantalla: pedir("otra-pantalla"),
  soltar: (carpeta, ficheros) => ipcRenderer.send("carpetas:soltar", carpeta, ficheros.map((f) => webUtils.getPathForFile(f)).filter(Boolean)),
  alCambiar: oir("carpetas"),
  alPasar: oir("cursor"),
  alAbrir: oir("abre"),
  alHaberProgramas: oir("programas"),
  alHaberIcono: oir("icono"),
});
