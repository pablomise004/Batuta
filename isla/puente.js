// Lo único que la página puede pedirle a la ventana
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("ventana", {
  medida: (ancho, alto) => ipcRenderer.send("medida", ancho, alto),
  alPasarPorEncima: (aviso) => ipcRenderer.on("encima", (_, si) => aviso(si)),
  latido: () => ipcRenderer.send("latido"),
  lista: () => ipcRenderer.send("lista"),
  otraPantalla: () => ipcRenderer.send("otra-pantalla"),
  alCambiarPantallas: (aviso) => ipcRenderer.on("pantallas", (_, cuantas) => aviso(cuantas)),
  ocultar: () => ipcRenderer.send("ocultar"),
  alOcultarse: (aviso) => ipcRenderer.on("oculta", (_, si) => aviso(si)),
  estado: (camara, raton) => ipcRenderer.send("estado", camara, raton),
  alOrdenar: (aviso) => ipcRenderer.on("orden", (_, orden) => aviso(orden)),
  arrancar: (si) => ipcRenderer.send("arrancar", si),
  alCambiarArranque: (aviso) => ipcRenderer.on("arranque", (_, si) => aviso(si)),
  visor: () => ipcRenderer.send("visor"),
  clave: () => ipcRenderer.send("clave"),
  telefono: () => ipcRenderer.send("telefono"),
  asomar: (si) => ipcRenderer.send("asomar", si),
  alSaludar: (aviso) => ipcRenderer.on("saludo", aviso),
  carpetas: (que) => ipcRenderer.send("carpetas", que),
  alCambiarCarpetas: (aviso) => ipcRenderer.on("carpetas", (_, cuales) => aviso(cuales)),
  alMudarse: (aviso) => ipcRenderer.on("mudanza", (_, llega) => aviso(llega)),
});
