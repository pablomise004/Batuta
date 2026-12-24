// Las carpetas del escritorio: baldosas con tus aplicaciones que se abren al pasar por encima.
// Una ventana transparente por pantalla, pegada al escritorio: detrás de todo, y a la vista con Win+D.
// Lo que se ve dentro es /web/carpetas.html; aquí están la ventana, los ficheros y abrir las aplicaciones.
// Tus accesos no se tocan: se guarda una copia, así que puedes borrar el del escritorio si quieres.
const { app, BrowserWindow, ipcMain, screen, shell } = require("electron");
const { spawn } = require("node:child_process");
const { createHash, randomUUID } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const LADO = 84, MARGEN = 28, PASO = 132; // la baldosa, y cómo se ponen las nuevas
const TONOS = ["neutro", "ambar", "coral", "rosa", "violeta", "azul", "turquesa", "verde"];
const SUELTA = 2500; // milisegundos sin que la mires tras los que una carpeta llamada por voz se recoge

module.exports = function carpetas({ datos, web, python, ayudante, anotar }) {
  const fichero = path.join(datos, "carpetas.json"), copias = path.join(datos, "carpetas"), dibujos = path.join(datos, "iconos");
  let todo = { si: true, carpetas: [] };
  try {
    const leido = JSON.parse(fs.readFileSync(fichero, "utf8"));
    if (Array.isArray(leido.carpetas)) todo = { si: leido.si !== false, carpetas: leido.carpetas };
  } catch {} // la primera vez no hay
  const ventanas = new Map(); // de cada pantalla: { v, zonas, dentro, agarrada, lista, encima }
  let cerrando = false, avisar = () => {};
  let programas = null; // los del menú Inicio, una vez pedidos

  const guardar = () => {
    fs.writeFileSync(`${fichero}.nuevo`, JSON.stringify(todo)); // primero aparte: si se va la luz a medias, no se pierden
    fs.renameSync(`${fichero}.nuevo`, fichero);
    avisar();
  };
  const buscar = (id) => todo.carpetas.find((c) => c.id === id);
  const pantallaDe = (c) => screen.getAllDisplays().find((d) => d.id === c.pantalla) ?? screen.getPrimaryDisplay();
  const de = (evento) => [...ventanas.values()].find((w) => !w.v.isDestroyed() && w.v.webContents === evento.sender);

  /** El ayudante de Python: hace lo que solo se puede pedir a Windows. Va contestando línea a línea. */
  function pedir(que, alLlegar = () => {}) {
    return new Promise((listo) => {
      const p = spawn(python, ["-X", "utf8", "-B", ayudante], { windowsHide: true, stdio: ["pipe", "pipe", "ignore"] });
      let resto = "";
      p.stdout.on("data", (d) => {
        const lineas = (resto + d).split("\n");
        resto = lineas.pop();
        for (const l of lineas) try { alLlegar(JSON.parse(l)); } catch {}
      });
      p.stdin.on("error", () => {});
      p.on("error", (e) => { anotar(`Las carpetas no han podido hablar con Windows: ${e.message}`, "fallo"); listo(); });
      p.on("close", listo);
      p.stdin.end(JSON.stringify(que));
    });
  }

  // ── Los iconos ──

  const sitioReal = (c) => (c.clase === "app" ? `shell:AppsFolder\\${c.sitio}` : c.clase === "acceso" ? path.join(copias, c.sitio) : c.sitio);
  const dibujo = (c) => path.join(dibujos, `${createHash("sha1").update(sitioReal(c)).digest("hex")}.png`);
  const icono = (c) => { try { return `data:image/png;base64,${fs.readFileSync(dibujo(c)).toString("base64")}`; } catch { return null; } };

  async function dibujar(cosas, alSalir = () => {}) {
    const faltan = cosas.filter((c) => !fs.existsSync(dibujo(c)));
    if (!faltan.length) return;
    fs.mkdirSync(dibujos, { recursive: true });
    const cual = new Map(faltan.map((c) => [dibujo(c), c]));
    await pedir({ iconos: faltan.map((c) => [sitioReal(c), dibujo(c)]) }, (r) => r.icono && alSalir(cual.get(r.icono)));
  }

  // ── Las ventanas ──

  function contar(w) {
    if (!w.lista || w.v.isDestroyed()) return;
    const suyas = todo.carpetas.filter((c) => pantallaDe(c).id === w.pantalla);
    w.v.webContents.send("carpetas", {
      pantallas: screen.getAllDisplays().length,
      carpetas: suyas.map(({ id, nombre, tono, x, y, cosas }) => ({ id, nombre, tono, x, y, cosas: cosas.map((c) => ({ id: c.id, nombre: c.nombre, app: c.clase === "app" ? c.sitio : null, icono: icono(c) })) })),
    });
  }

  const suya = (w) => String(w.v.getNativeWindowHandle().readBigUInt64LE());
  function pegar(w) {
    if (w.v.isDestroyed()) return;
    return pedir({ pegar: suya(w) }, (r) => r.pegada || anotar("No se encuentra el escritorio: las carpetas quedan sueltas", "fallo"));
  }

  function crear(pantalla) {
    const v = new BrowserWindow({
      ...pantalla.workArea, frame: false, transparent: true, resizable: false, movable: false, hasShadow: false, show: false,
      skipTaskbar: true, focusable: false, title: "Carpetas de Batuta",
      webPreferences: { preload: path.join(__dirname, "puente-carpetas.js"), contextIsolation: true, sandbox: true },
    });
    const w = { v, pantalla: pantalla.id, zonas: [], dentro: false, agarrada: false, lista: false, encima: false };
    ventanas.set(pantalla.id, w);
    const cargar = () => v.isDestroyed() || v.loadURL(`${web}/web/carpetas.html`);
    v.setIgnoreMouseEvents(true);
    v.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    v.webContents.on("will-navigate", (e) => e.preventDefault());
    v.webContents.on("did-fail-load", () => setTimeout(cargar, 1000)); // Batuta aún está arrancando
    v.webContents.on("render-process-gone", (_, { reason }) => {
      if (cerrando || reason === "clean-exit") return;
      anotar(`Se han caído las carpetas (${reason}): se vuelven a cargar`, "fallo");
      w.lista = false;
      setTimeout(cargar, 1000);
    });
    // Si se reinicia el explorador, se lleva las ventanas que colgaban de él
    v.on("closed", () => {
      if (ventanas.get(pantalla.id) !== w) return;
      ventanas.delete(pantalla.id);
      if (!cerrando) setTimeout(repasar, 3000);
    });
    cargar();
  }

  /** Que haya una ventana en cada pantalla con carpetas, y ninguna de más: sin carpetas no se gasta nada. */
  function repasar() {
    if (cerrando) return;
    const hacen = new Map(todo.si ? todo.carpetas.map((c) => [pantallaDe(c).id, pantallaDe(c)]) : []);
    for (const [id, w] of ventanas) {
      if (hacen.has(id)) continue;
      ventanas.delete(id);
      if (!w.v.isDestroyed()) w.v.destroy();
    }
    for (const [id, pantalla] of hacen) {
      const w = ventanas.get(id);
      if (!w) crear(pantalla);
      else {
        w.v.setBounds(pantalla.workArea);
        contar(w);
      }
    }
  }

  /** Por encima de todo mientras la usas sin tener el escritorio a la vista: al estrenarla o al llamarla. */
  function traer(w, si) {
    if (w.v.isDestroyed() || w.encima === si) return;
    w.encima = si;
    if (si) pedir({ traer: suya(w) }); // `setAlwaysOnTop` no hace nada con una ventana que cuelga del escritorio
    else pegar(w);
  }

  // ── Cambios ──

  function sitioLibre(pantalla) {
    const { width, height } = pantalla.workArea;
    const suyas = todo.carpetas.filter((c) => pantallaDe(c).id === pantalla.id);
    for (let x = width - LADO - MARGEN; x > 0; x -= PASO)
      for (let y = MARGEN; y + PASO < height; y += PASO)
        if (!suyas.some((c) => Math.abs(c.x - x) < PASO - 10 && Math.abs(c.y - y) < PASO - 10)) return { x, y };
    return { x: MARGEN, y: MARGEN };
  }

  let estrena = null; // la que se acaba de crear: se enseña abierta, para ponerle nombre
  function nueva(pantalla = screen.getPrimaryDisplay()) {
    const usados = todo.carpetas.map((c) => c.tono);
    const tono = TONOS.slice(1).find((t) => !usados.includes(t)) ?? "neutro";
    const c = { id: randomUUID(), nombre: "Carpeta", tono, pantalla: pantalla.id, ...sitioLibre(pantalla), cosas: [] };
    todo.carpetas.push(c);
    todo.si = true;
    estrena = c.id;
    guardar();
    repasar();
    const w = ventanas.get(pantalla.id);
    if (w?.lista) ensenar(w, c.id, "editar");
  }

  function ensenar(w, id, como) {
    if (estrena === id) estrena = null;
    traer(w, true);
    w.v.webContents.send("abre", id, como);
  }

  function anadir(carpeta, nuevas) {
    for (const n of nuevas) if (!carpeta.cosas.some((c) => c.clase === n.clase && (c.origen ?? c.sitio) === (n.origen ?? n.sitio))) carpeta.cosas.push({ id: randomUUID(), ...n });
    guardar();
    repasar();
    dibujar(carpeta.cosas).then(repasar);
  }

  function deRuta(ruta) {
    const nombre = path.basename(ruta).replace(/\.(lnk|url|exe)$/i, "").replace(/ - Acceso directo$/i, "");
    const ext = path.extname(ruta).toLowerCase();
    if (ext !== ".lnk" && ext !== ".url") return { clase: "ruta", nombre, sitio: ruta };
    fs.mkdirSync(copias, { recursive: true });
    const copia = `${randomUUID()}${ext}`;
    fs.copyFileSync(ruta, path.join(copias, copia));
    return { clase: "acceso", nombre, sitio: copia, origen: ruta };
  }

  function olvidar(cosa) {
    if (cosa.clase === "acceso") fs.rm(sitioReal(cosa), { force: true }, () => {});
    if (cosa.clase !== "app") fs.rm(dibujo(cosa), { force: true }, () => {}); // los de las aplicaciones los usa la lista
  }

  async function abrirCosa(c) {
    if (c.clase === "app") return void spawn(path.join(process.env.SystemRoot ?? "C:\\Windows", "explorer.exe"), [sitioReal(c)], { detached: true, stdio: "ignore" }).unref();
    const mal = await shell.openPath(sitioReal(c));
    if (mal) anotar(`No se ha podido abrir ${c.nombre}: ${mal}`, "fallo");
  }

  const oir = (que, hacer) => ipcMain.on(`carpetas:${que}`, (evento, ...datos) => {
    const w = de(evento);
    if (w) try { hacer(w, ...datos); } catch (e) { anotar(`Carpetas, ${que}: ${e.message}`, "fallo"); }
  });
  const numero = (n, tope) => Math.min(Math.max(Math.round(+n || 0), 0), tope);

  oir("lista", async (w) => {
    w.lista = true;
    contar(w);
    w.v.showInactive();
    await pegar(w);
    if (estrena && todo.carpetas.some((c) => c.id === estrena && pantallaDe(c).id === w.pantalla)) ensenar(w, estrena, "editar");
  });
  oir("zonas", (w, zonas) => (w.zonas = Array.isArray(zonas) ? zonas : []));
  oir("agarrar", (w, si) => (w.agarrada = si === true));
  oir("recogida", (w) => traer(w, false));
  oir("teclado", (w, si) => {
    w.v.setFocusable(si === true);
    w.v.setSkipTaskbar(true); // al dejarle el teclado, Windows la pondría en la barra de tareas
    if (si) w.v.focus();
    else if (!w.encima) pegar(w);
  });
  oir("abrir", (_, carpeta, cosa) => {
    const c = buscar(carpeta)?.cosas.find((x) => x.id === cosa);
    if (c) abrirCosa(c);
  });
  oir("cambiar", (w, id, nuevo) => {
    const c = buscar(id);
    if (!c || !nuevo) return;
    const { width, height } = pantallaDe(c).workArea;
    if (typeof nuevo.nombre === "string") c.nombre = nuevo.nombre.trim().slice(0, 40) || "Carpeta";
    if (TONOS.includes(nuevo.tono)) c.tono = nuevo.tono;
    if ("x" in nuevo) Object.assign(c, { x: numero(nuevo.x, width - LADO), y: numero(nuevo.y, height - LADO) });
    if (Array.isArray(nuevo.orden)) c.cosas.sort((a, b) => nuevo.orden.indexOf(a.id) - nuevo.orden.indexOf(b.id));
    guardar();
    contar(w);
  });
  oir("quitar", (_, id, cosa) => {
    const c = buscar(id);
    if (!c) return;
    const fuera = cosa ? c.cosas.filter((x) => x.id === cosa) : c.cosas;
    fuera.forEach(olvidar);
    if (cosa) c.cosas = c.cosas.filter((x) => x.id !== cosa);
    else todo.carpetas = todo.carpetas.filter((x) => x !== c);
    guardar();
    repasar();
  });
  oir("soltar", (_, id, rutas) => {
    const c = buscar(id);
    if (c && Array.isArray(rutas)) anadir(c, rutas.filter((r) => typeof r === "string" && path.isAbsolute(r) && fs.existsSync(r)).slice(0, 40).map(deRuta));
  });
  oir("app", (_, id, sitio) => {
    const c = buscar(id), p = programas?.find((x) => x.sitio === sitio);
    const esta = c?.cosas.find((x) => x.clase === "app" && x.sitio === sitio);
    if (esta) {
      c.cosas = c.cosas.filter((x) => x !== esta);
      guardar();
      repasar();
    } else if (c && p) anadir(c, [p]);
  });
  oir("programas", async (w) => {
    const enviar = () => w.v.isDestroyed() || w.v.webContents.send("programas", programas.map((p) => ({ sitio: p.sitio, nombre: p.nombre, icono: icono(p) })));
    if (programas) enviar();
    await pedir({ programas: true }, (r) => r.programas && (programas = r.programas.map(([nombre, sitio]) => ({ clase: "app", nombre, sitio }))));
    if (!programas) return;
    enviar();
    await dibujar(programas, (p) => w.v.isDestroyed() || w.v.webContents.send("icono", p.sitio, icono(p)));
  });
  oir("otra-pantalla", (_, id) => {
    const c = buscar(id), todas = screen.getAllDisplays();
    if (!c || todas.length < 2) return;
    const otra = todas[(todas.findIndex((d) => d.id === pantallaDe(c).id) + 1) % todas.length];
    Object.assign(c, sitioLibre(otra), { pantalla: otra.id });
    estrena = c.id;
    guardar();
    repasar();
    const w = ventanas.get(otra.id);
    if (w?.lista) ensenar(w, c.id, "editar");
  });

  return {
    empezar: repasar,
    recolocar: repasar,
    nueva: () => nueva(),
    get si() { return todo.si; },
    get cuantas() { return todo.carpetas.length; },
    alCambiar: (aviso) => (avisar = aviso),
    poner(si) {
      todo.si = si;
      guardar();
      repasar();
    },
    /** La han pedido hablando: sale encima de todo y se recoge sola si no la usas. */
    llamar(id) {
      const c = buscar(id), w = c && ventanas.get(pantallaDe(c).id);
      if (w?.lista) ensenar(w, id, SUELTA);
    },
    /** Lo llama la isla cada vez que se mueve el cursor: una ventana que se atraviesa no se entera sola. */
    cursor(p) {
      for (const w of ventanas.values()) {
        if (w.v.isDestroyed() || !w.lista) continue;
        const { x, y } = w.v.getBounds();
        const dentro = w.agarrada || w.zonas.some((z) => p.x >= x + z.x && p.x < x + z.x + z.ancho && p.y >= y + z.y && p.y < y + z.y + z.alto);
        if (dentro === w.dentro) continue;
        w.dentro = dentro;
        w.v.setIgnoreMouseEvents(!dentro);
        w.v.webContents.send("cursor", dentro);
      }
    },
    cerrar() {
      cerrando = true;
      for (const w of ventanas.values()) if (!w.v.isDestroyed()) w.v.destroy();
    },
  };
};
