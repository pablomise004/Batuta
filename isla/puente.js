// Lo único que la página puede pedirle a la ventana
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("ventana", {
  medida: (ancho, alto) => ipcRenderer.send("medida", ancho, alto),
  alPasarPorEncima: (aviso) => ipcRenderer.on("encima", (_, si) => aviso(si)),
  latido: () => ipcRenderer.send("latido"),
  lista: () => ipcRenderer.send("lista"),
  otraPantalla: () => ipcRenderer.send("otra-pantalla"),
  alCambiarPantallas: (aviso) => ipcRenderer.on("pantallas", (_, cuantas) => aviso(cuantas)),
  visor: () => ipcRenderer.send("visor"),
  alSaludar: (aviso) => ipcRenderer.on("saludo", aviso),
  alMudarse: (aviso) => ipcRenderer.on("mudanza", (_, llega) => aviso(llega)),
});
