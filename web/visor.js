"use strict";

const $ = (id) => document.getElementById(id);
const estilo = getComputedStyle(document.documentElement);
const color = (nombre) => estilo.getPropertyValue("--" + nombre).trim();

const DEDOS = [
  { id: "pulgar", nombre: "Pulgar", puntos: [0, 1, 2, 3, 4] },
  { id: "indice", nombre: "Índice", puntos: [0, 5, 6, 7, 8] },
  { id: "corazon", nombre: "Corazón", puntos: [0, 9, 10, 11, 12] },
  { id: "anular", nombre: "Anular", puntos: [0, 13, 14, 15, 16] },
  { id: "menique", nombre: "Meñique", puntos: [0, 17, 18, 19, 20] },
].map((d) => ({ ...d, color: color(d.id) }));
const PALMA = [5, 9, 13, 17];
const PINZAS = DEDOS.slice(1);
const LARGO_PINZA = 1.2; // «palmas» que caben en la barra

const GESTOS = {
  apuntar: ["Apuntar", "Mueve el cursor. Despacio, fino; rápido, cruza de pantalla."],
  pinza_indice: ["Clic izquierdo", "El clic se da al separar los dedos. Si mantienes, podrás arrastrar."],
  arrastrar: ["Arrastrar", "Mueve la mano. Separa los dedos para soltar."],
  pinza_corazon: ["Clic derecho", "Pulgar y corazón juntos."],
  perilla: ["Volumen", "Gira la mano: a la derecha sube y a la izquierda baja."],
  pinza_anular: ["Clic de rueda", "Pulgar con anular o meñique: abre enlaces en otra pestaña."],
  pinza_menique: ["Clic de rueda", "Pulgar con anular o meñique: abre enlaces en otra pestaña."],
  dos: ["Scroll", "Dedos hacia arriba, sube; hacia abajo, baja. Cuanto más, más rápido. Apunta a la pantalla para parar."],
  palma: ["Mano abierta", "El cursor espera. Vuelve al centro y sigue apuntando."],
  puno: ["Puño", "Mantenlo un momento para pausarlo todo."],
  pulgar: ["Pulgar arriba", "Servirá para confirmar; de momento solo lo reconozco."],
  libre: ["Mano suelta", "Veo la mano, pero no es ningún gesto: no hago nada."],
};

// ── Conexión ──

let canal, caida = false;
let ultimo = { camara: "apagada", raton: false };
let foto = null;
let pintar = false;

function conectar() {
  canal = new WebSocket(`ws://${location.host}/canal`);
  canal.binaryType = "arraybuffer";
  canal.onmessage = (e) => recibir(e.data);
  // Si Batuta se ha cerrado y abierto, puede ser otra versión: esta página sería la antigua
  canal.onopen = () => (caida ? location.reload() : avisarSiMiro());
  canal.onclose = () => {
    caida = true;
    mostrarEstado({ camara: "desconectada", raton: false });
    setTimeout(conectar, 1000);
  };
}

async function recibir(datos) {
  if (typeof datos === "string") {
    const { voz, clave, audio, movil, servidor, clave_vista, salud } = JSON.parse(datos);
    if (salud) recibirSalud(salud);
    if (clave_vista) recibirClaveVista(clave_vista);
    if (voz) recibirVoz(voz);
    if (clave !== undefined) recibirClave(clave);
    if (movil) recibirMovil(movil);
    if (servidor !== undefined) recibirServidor(servidor);
    if (audio) recibirAudio(audio);
    return;
  }
  const largo = new DataView(datos).getUint32(0, true);
  const estado = JSON.parse(new TextDecoder().decode(new Uint8Array(datos, 4, largo)));
  if (datos.byteLength > 4 + largo) {
    const nueva = await createImageBitmap(new Blob([new Uint8Array(datos, 4 + largo)], { type: "image/jpeg" }));
    foto?.close();
    foto = nueva;
  }
  mostrarEstado(estado);
  apuntarLectura(estado);
  ponerMarcha(estado);
  pintar = true;
  if (miro()) animarMano();
}

const mandar = (orden) => canal?.readyState === WebSocket.OPEN && canal.send(JSON.stringify(orden));

// ── Estado general ──

const PORTADA = {
  apagada: ["La cámara está apagada", "La imagen se analiza en tu ordenador: ni se guarda ni sale de aquí."],
  abriendo: ["Encendiendo la cámara…", "Tarda un par de segundos."],
  error: ["La cámara no funciona", ""],
  desconectada: ["Batuta no está en marcha", "Ábrela y esta página se conectará sola."],
};

function mostrarEstado(e) {
  const antes = ultimo;
  ultimo = e;
  const encendida = e.camara === "encendida";
  document.body.dataset.camara = e.camara;

  if (e.camara !== antes.camara || !mostrarEstado.hecho) {
    mostrarEstado.hecho = true;
    if (!encendida) {
      const [titulo, texto] = PORTADA[e.camara];
      $("portada-titulo").textContent = titulo;
      $("portada-texto").textContent = e.error ?? texto;
      rastros.clear();
      mostrarManos(e);
    }
    const ocupada = e.camara === "abriendo" || e.camara === "desconectada";
    $("portada-boton").hidden = ocupada;
    $("camara").disabled = $("portada-boton").disabled = ocupada;
    $("camara").textContent = encendida ? "Apagar cámara" : "Encender cámara";
    $("raton").disabled = $("fallo").disabled = !encendida;
    $("rapida").disabled = $("avisos").disabled = e.camara === "desconectada";
  }
  if (e.ajustes) {
    ponerAjustes(e.ajustes);
    $("rapida").setAttribute("aria-checked", e.ajustes.rapida);
    $("avisos").setAttribute("aria-checked", e.ajustes.avisos);
  }
  $("raton").setAttribute("aria-checked", e.raton);
  const texto = !encendida
    ? PORTADA[e.camara][0]
    : e.pausado
      ? "En pausa. Mantén el puño un momento para seguir."
    : e.raton
      ? "Tu mano mueve el ratón. F8 lo para al instante."
      : "Solo miro: el ratón no se mueve.";
  if ($("estado").textContent !== texto) $("estado").textContent = texto;
  if (!encendida) return;
  mostrarManos(e);
}

// ── Panel ──

function crearFilas(caja, dedos, umbral) {
  for (const d of dedos) {
    const fila = document.createElement("div");
    fila.className = "fila";
    fila.style.setProperty("--color", d.color);
    fila.innerHTML = `<span>${d.nombre}</span><div class="pista"><div class="relleno"></div></div><span class="valor">–</span>`;
    if (umbral) {
      const marca = document.createElement("i");
      marca.className = "umbral";
      fila.children[1].append(marca);
    }
    caja.append(fila);
    d[umbral ? "filaPinza" : "filaDedo"] = fila;
  }
}
crearFilas($("dedos"), DEDOS, false);
crearFilas($("pinzas"), PINZAS, true);

function ponerFila(fila, parte, texto, si) {
  fila.querySelector(".relleno").style.transform = `scaleX(${Math.max(0, Math.min(1, parte))})`;
  fila.lastElementChild.textContent = texto;
  fila.classList.toggle("si", si);
}

let lentoDesde = null;
let ultimoClic = null;
const cuentas = { izquierdo: 0, derecho: 0, rueda: 0 };

function contarClics(eventos) {
  if (ultimoClic === null) ultimoClic = eventos.at(-1)?.id ?? 0; // los de antes de abrir no cuentan
  for (const ev of eventos) {
    if (ev.id <= ultimoClic) continue;
    ultimoClic = ev.id;
    const caja = document.querySelector(`#clics [data-boton="${ev.boton}"]`);
    caja.firstElementChild.textContent = ++cuentas[ev.boton];
    caja.animate([{ background: "#4a4a4a", transform: "scale(0.96)" }, {}], { duration: 320, easing: "ease-out" });
    ondas.push({ t: performance.now(), boton: ev.boton });
    apuntarClic(ev.boton);
  }
}

const cifra = (n, d = 0) => n.toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });

function mostrarManos(e) {
  const mano = e.manos?.find((m) => m.principal);
  let [titulo, texto] = mano ? GESTOS[e.gesto] : ["Sin mano", "Levanta una mano delante de la cámara."];
  if (e.pausado) [titulo, texto] = ["En pausa", "Mantén el puño un momento para seguir."];
  if ($("gesto").textContent !== titulo) {
    $("gesto").textContent = titulo;
    $("gesto-texto").textContent = texto;
    const ficha = LEYENDA.find((g) => g.id === (e.pausado ? "pausa" : mano ? TARJETA[e.gesto] : "recolocar"));
    $("gesto-dibujo").replaceChildren(...(ficha ? [dibujarGesto(ficha)] : []));
    $("gesto-dibujo").classList.toggle("nadie", !mano);
  }

  for (const d of DEDOS) {
    const v = mano?.dedos[d.id];
    ponerFila(d.filaDedo, v ? (v.alcance - 0.55) / 0.75 : 0, v ? (v.estirado ? "estirado" : "doblado") : "–", !!v?.estirado);
  }
  for (const d of PINZAS) {
    const v = mano?.pinzas[d.id];
    ponerFila(d.filaPinza, v ? v / LARGO_PINZA : 0, v ? `${cifra(v * 100)} %` : "–", !!v && v < e.umbrales[1]);
    if (e.umbrales) d.filaPinza.querySelector(".umbral").style.left = `${(e.umbrales[0] / LARGO_PINZA) * 100}%`;
  }
  $("giro").textContent = mano ? `${mano.giro}°` : "–";
  $("aguja").setAttribute("transform", `rotate(${mano?.giro ?? 0})`);

  iluminarLeyenda(mano ? e.gesto : null, e.aviso?.codigo, e.pausado);
  document.body.classList.toggle("pausado", !!e.pausado);
  const s = e.aviso;
  $("situacion").hidden = !s?.texto;
  if (s?.texto) {
    const [texto, barra] = $("situacion").children;
    if (texto.textContent !== s.texto) texto.textContent = s.texto;
    barra.style.transform = `scaleX(${s.espera})`;
  }

  if (!e.ms) return;
  contarClics(e.eventos);
  $("t-fps").textContent = cifra(e.fps);
  $("t-manos").textContent = `${cifra(e.ms.manos)} ms`;
  $("t-gestos").textContent = `${cifra(e.ms.gestos, 1)} ms`;
  $("t-total").textContent = `${cifra(e.ms.total)} ms`;
  $("t-imagen").textContent = `${cifra(e.ms.imagen, 1)} ms`;
  const { manos, gestos, imagen, total } = e.ms;
  for (const [paso, ms] of Object.entries({ espera: total - manos - gestos - imagen, manos, gestos, imagen }))
    document.querySelector(`#recorrido [data-paso="${paso}"]`).style.flexGrow = Math.max(ms, 0).toFixed(1);
  $("t-luz").textContent = `${cifra((e.luz / 255) * 100)} %`;
  $("t-fps").parentElement.classList.toggle("mal", e.fps > 0 && e.fps < 20);

  // Con poca luz la cámara alarga cada foto y hace muchas menos
  if (e.fps >= 20 || !e.fps) lentoDesde = null;
  else lentoDesde ??= performance.now();
  const aviso = lentoDesde && performance.now() - lentoDesde > 2000
    ? `Voy a tirones: con poca luz la cámara hace menos fotos. ${e.ajustes.rapida ? "Enciende una lámpara delante de ti." : "Activa «Cámara rápida» en Ajustes."}`
    : "";
  $("aviso").hidden = !aviso;
  $("aviso").textContent = aviso;
}

// ── Dibujo sobre la cámara ──

const lienzo = $("lienzo");
const g = lienzo.getContext("2d");
const opciones = { fondo: "camara", numeros: false, rastro: true, pantallas: true };
const rastros = new Map();
const ondas = [];
const COLOR_BOTON = { izquierdo: color("indice"), derecho: color("corazon"), rueda: color("anular") };

function etiqueta(texto, x, y, tinta = "#fff") {
  g.font = '600 20px Geist, "Segoe UI", sans-serif';
  const ancho = g.measureText(texto).width + 20;
  x = Math.max(8, Math.min(lienzo.width - ancho - 8, x - ancho / 2));
  y = Math.max(8, Math.min(lienzo.height - 42, y));
  g.fillStyle = "rgb(18 18 18 / 0.86)";
  g.beginPath();
  g.roundRect(x, y, ancho, 34, 7);
  g.fill();
  g.fillStyle = tinta;
  g.textBaseline = "middle";
  g.textAlign = "left";
  g.fillText(texto, x + 10, y + 18);
}

function linea(puntos, trazo, grosor) {
  g.strokeStyle = trazo;
  g.lineWidth = grosor;
  g.beginPath();
  puntos.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
  g.stroke();
}

function dibujarMano(m, e, ahora) {
  const p = m.puntos.map(([x, y, z]) => [x * lienzo.width, y * lienzo.height, z]);
  const tam = Math.hypot(p[9][0] - p[0][0], p[9][1] - p[0][1]);
  const grosor = Math.max(3, tam * 0.045);
  g.globalAlpha = m.principal ? 1 : 0.5;

  if (opciones.rastro && m.principal) {
    const r = rastros.get(m.lado) ?? rastros.set(m.lado, []).get(m.lado);
    r.push({ x: p[8][0], y: p[8][1], t: ahora });
    while (r.length && ahora - r[0].t > 700) r.shift();
    for (let i = 1; i < r.length; i++) {
      g.globalAlpha = 0.65 * (1 - (ahora - r[i].t) / 700);
      linea([[r[i - 1].x, r[i - 1].y], [r[i].x, r[i].y]], DEDOS[1].color, grosor * 0.8);
    }
    g.globalAlpha = 1;
  }

  // Palma
  g.fillStyle = "rgb(255 255 255 / 0.10)";
  g.beginPath();
  [0, 1, 5, 9, 13, 17].forEach((i, n) => (n ? g.lineTo(p[i][0], p[i][1]) : g.moveTo(p[i][0], p[i][1])));
  g.fill();
  linea(PALMA.map((i) => p[i]), "rgb(255 255 255 / 0.55)", grosor * 0.7);

  // Huesos y articulaciones: cuanto más cerca de la cámara, más gordas
  for (const d of DEDOS) {
    const estirado = m.dedos[d.id].estirado;
    linea(d.puntos.map((i) => p[i]), d.color, estirado ? grosor * 1.25 : grosor * 0.7);
    for (const i of d.puntos.slice(1)) {
      const radio = grosor * (1.05 - Math.max(-0.2, Math.min(0.1, p[i][2])) * 3);
      g.fillStyle = "#fff";
      g.beginPath();
      g.arc(p[i][0], p[i][1], radio, 0, 7);
      g.fill();
      g.fillStyle = d.color;
      g.beginPath();
      g.arc(p[i][0], p[i][1], radio * 0.62, 0, 7);
      g.fill();
    }
  }
  g.fillStyle = "#fff";
  g.beginPath();
  g.arc(p[0][0], p[0][1], grosor * 1.2, 0, 7);
  g.fill();

  // Hilo entre el pulgar y el dedo más cercano
  if (m.principal) {
    const cerca = PINZAS.reduce((a, b) => (m.pinzas[a.id] < m.pinzas[b.id] ? a : b));
    const dist = m.pinzas[cerca.id];
    if (dist < 0.7 && m.postura !== "puno") {
      const a = p[4], b = p[cerca.puntos[4]];
      g.setLineDash(e.gesto.startsWith("pinza") || e.gesto === "arrastrar" ? [] : [8, 8]);
      linea([a, b], "#fff", 3);
      g.setLineDash([]);
      etiqueta(`${cifra(dist * 100)} %`, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 56, cerca.color);
    }
  }

  if (opciones.numeros) {
    g.font = '600 15px Geist, "Segoe UI", sans-serif';
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.lineWidth = 4;
    g.strokeStyle = "#121212";
    g.fillStyle = "#fff";
    p.forEach(([x, y], i) => {
      g.strokeText(i, x + grosor * 2.4, y);
      g.fillText(i, x + grosor * 2.4, y);
    });
  }
  const gesto = m.principal ? GESTOS[e.gesto][0] : e.manda && m.lado !== e.manda ? "No manda" : e.manos.some((o) => o.principal) ? "En espera" : "Esperando a la otra";
  etiqueta(`${gesto} · ${m.lado}, ${cifra(m.confianza * 100)} % segura`, p[0][0], p[0][1] + grosor * 2 + 10);
  g.globalAlpha = 1;
}

// Mapa de tus monitores con el cursor dentro
function dibujarPantallas(e) {
  const x0 = Math.min(...e.pantallas.map((p) => p[0]));
  const y0 = Math.min(...e.pantallas.map((p) => p[1]));
  const x1 = Math.max(...e.pantallas.map((p) => p[2]));
  const y1 = Math.max(...e.pantallas.map((p) => p[3]));
  const escala = Math.min(340 / (x1 - x0), 150 / (y1 - y0));
  const ox = lienzo.width - (x1 - x0) * escala - 24;
  const oy = lienzo.height - (y1 - y0) * escala - 24;
  g.lineWidth = 2;
  for (const [a, b, c, d] of e.pantallas) {
    g.beginPath();
    g.roundRect(ox + (a - x0) * escala + 3, oy + (b - y0) * escala + 3, (c - a) * escala - 6, (d - b) * escala - 6, 7);
    g.fillStyle = "rgb(18 18 18 / 0.8)";
    g.strokeStyle = "rgb(255 255 255 / 0.55)";
    g.fill();
    g.stroke();
  }
  g.save();
  g.translate(ox + (e.cursor[0] - x0) * escala, oy + (e.cursor[1] - y0) * escala);
  g.fillStyle = e.congelado ? color("texto2") : color("acento");
  g.beginPath();
  [[0, 0], [0, 20], [5, 15], [9, 23], [13, 21], [9, 14], [15, 14]].forEach(([a, b], i) => (i ? g.lineTo(a, b) : g.moveTo(a, b)));
  g.closePath();
  g.fill();
  g.restore();
}

function dibujarOndas(e, ahora) {
  while (ondas.length && ahora - ondas[0].t > 450) ondas.shift();
  const m = e.manos.find((m) => m.principal);
  if (!m) return;
  for (const o of ondas) {
    const k = (ahora - o.t) / 450;
    g.globalAlpha = 1 - k;
    g.strokeStyle = COLOR_BOTON[o.boton];
    g.lineWidth = 6;
    g.beginPath();
    g.arc(m.puntos[4][0] * lienzo.width, m.puntos[4][1] * lienzo.height, 14 + 60 * (1 - (1 - k) ** 3), 0, 7);
    g.stroke();
  }
  g.globalAlpha = 1;
}

// Se ilumina el lado al que se acerca la mano, más cuanto más cerca
function dibujarBorde(e) {
  const { width: W, height: H } = lienzo;
  const hondo = 110;
  const lados = {
    izquierda: [0, 0, hondo, 0], derecha: [W, 0, W - hondo, 0], arriba: [0, 0, 0, hondo], abajo: [0, H, 0, H - hondo],
  };
  for (const [lado, fuerza] of Object.entries(e.aviso.bordes)) {
    if (!fuerza) continue;
    const luz = g.createLinearGradient(...lados[lado]);
    luz.addColorStop(0, `rgb(255 178 36 / ${0.8 * fuerza})`);
    luz.addColorStop(1, "rgb(255 178 36 / 0)");
    g.fillStyle = luz;
    g.fillRect(0, 0, W, H);
  }
}

function dibujarCara(e) {
  if (!e.cara) return;
  const [x0, y0, x1, y1] = e.cara;
  g.strokeStyle = "rgb(255 255 255 / 0.45)";
  g.lineWidth = 2;
  g.setLineDash([6, 8]);
  g.beginPath();
  g.roundRect(x0, y0, x1 - x0, Math.min(y1, lienzo.height - 4) - y0, 12);
  g.stroke();
  g.setLineDash([]);
  etiqueta("Cara y cuello: aquí no busco", (x0 + x1) / 2, y0 - 44, "#c9c9c9");
}

function dibujarScroll(e) {
  const m = e.manos.find((m) => m.principal);
  if (!m || !e.scroll.activo) return;
  const x = ((m.puntos[8][0] + m.puntos[12][0]) / 2) * lienzo.width;
  const y = ((m.puntos[8][1] + m.puntos[12][1]) / 2) * lienzo.height;
  const v = e.scroll.velocidad;
  if (v) linea([[x, y], [x, y - v * 8]], color("acento"), 6); // hacia dónde va y lo rápido
  etiqueta(v > 0 ? "Subiendo" : v < 0 ? "Bajando" : "Scroll parado", x, y - 64, color("acento"));
}

function dibujar() {
  const e = ultimo;
  const [ancho, alto] = e.tam;
  if (lienzo.width !== ancho || lienzo.height !== alto) [lienzo.width, lienzo.height] = [ancho, alto];
  g.lineCap = g.lineJoin = "round";
  g.fillStyle = "#0a0a0a";
  g.fillRect(0, 0, ancho, alto);
  if (foto && opciones.fondo !== "nada") {
    g.globalAlpha = opciones.fondo === "tenue" ? 0.3 : 1;
    g.drawImage(foto, 0, 0, ancho, alto);
    g.globalAlpha = 1;
  }
  const ahora = performance.now();
  dibujarCara(e);
  dibujarBorde(e);
  for (const m of e.manos) dibujarMano(m, e, ahora);
  dibujarOndas(e, ahora);
  if (opciones.pantallas) dibujarPantallas(e);
  dibujarScroll(e);
}

// ── Mano en 3D ──

const tres = $("tres");
const h = tres.getContext("2d");
const quieto = matchMedia("(prefers-reduced-motion: reduce)");

let real3D = 0;
let manoReal = null; // se prepara la primera vez que se elige

function dibujar3D(ahora) {
  const { width: W, height: H } = tres;
  const mano = ultimo.manos?.find((m) => m.principal);
  if (opciones.mano === "real") {
    if (mano && ahora - real3D < 30) return; // con 30 por segundo sobra: la cámara no da más
    real3D = ahora;
    if (mano) manoReal.dibujar(mano, quieto.matches ? 0.35 : Math.sin(ahora / 1900) * 0.75, ahora);
    else manoReal.borrar();
    return;
  }
  h.clearRect(0, 0, W, H);
  if (!mano) return;
  const a = quieto.matches ? 0.7 : Math.sin(ahora / 1400) * 1.1;
  const p = mano.mundo.map(([x, y, z]) => {
    const fondo = z * Math.cos(a) - x * Math.sin(a);
    const escala = 2500 / (1 + fondo * 3); // los puntos vienen en metros
    return [W / 2 + (x * Math.cos(a) + z * Math.sin(a)) * escala, H / 2 + y * escala, fondo];
  });
  h.lineCap = h.lineJoin = "round";
  const trazo = (indices, tinta, grosor) => {
    h.strokeStyle = tinta;
    h.lineWidth = grosor;
    h.beginPath();
    indices.forEach((i, n) => (n ? h.lineTo(p[i][0], p[i][1]) : h.moveTo(p[i][0], p[i][1])));
    h.stroke();
  };
  trazo(PALMA, "#777", 8);
  const fondoDe = (d) => p[d.puntos[4]][2];
  for (const d of [...DEDOS].sort((x, y) => fondoDe(y) - fondoDe(x))) {
    trazo(d.puntos, d.color, 12);
    for (const i of d.puntos.slice(1)) {
      h.fillStyle = "#fff";
      h.beginPath();
      h.arc(p[i][0], p[i][1], Math.max(4, 9 - p[i][2] * 60), 0, 7);
      h.fill();
    }
  }
}

function fotograma(ahora) {
  if (ultimo.camara === "encendida" && pintar) {
    pintar = false;
    dibujar();
  }
  dibujar3D(ahora);
  otro = miro() && ultimo.camara === "encendida" ? requestAnimationFrame(fotograma) : 0;
}
/** Solo se dibuja con la cámara encendida y esta página delante. */
let otro = 0;
const animarMano = () => (otro ||= requestAnimationFrame(fotograma));

// ── Controles ──

const cambiarCamara = () => mandar({ camara: ultimo.camara !== "encendida" });
$("camara").onclick = cambiarCamara;
$("portada-boton").onclick = cambiarCamara;
$("raton").onclick = () => mandar({ raton: !ultimo.raton });
$("fallo").onclick = () => {
  mandar({ fallo: true });
  $("fallo-texto").textContent = "Guardado. Cuéntame qué querías hacer y qué ha pasado.";
};
$("avisos").onclick = () => mandar({ ajustes: { avisos: !ultimo.ajustes.avisos } });
$("rapida").onclick = () => mandar({ ajustes: { rapida: !ultimo.ajustes.rapida } });

const AJUSTES = {
  sensibilidad: (v) => `× ${cifra(v, 1)}`,
  suavidad: (v) => `${cifra(v * 100)} %`,
  scroll: (v) => `× ${cifra(v, 1)}`,
  firmeza: (v) => `${cifra(v * 100)} %`,
  arrastre: (v) => `${cifra(v, 1)} s`,
};
let tocado = -1e4;

function ponerAjuste(id, valor) {
  const c = $(id);
  c.value = valor;
  c.style.setProperty("--parte", `${((c.value - c.min) / (c.max - c.min)) * 100}%`);
  $("v-" + id).textContent = AJUSTES[id](+c.value);
  dibujarAjuste(id, +c.value);
}
function ponerAjustes(a) {
  if (performance.now() - tocado < 600) return; // mientras lo mueves, mandas tú
  for (const id in AJUSTES) if (+$(id).value !== a[id] || !$("v-" + id).textContent) ponerAjuste(id, a[id]);
}
for (const id in AJUSTES) {
  $(id).oninput = () => {
    tocado = performance.now();
    ponerAjuste(id, $(id).value);
    mandar({ ajustes: { [id]: +$(id).value } });
  };
}

// Grupos en los que solo puede haber una opción elegida
function elegirUna(botones, alElegir, inicial) {
  const elegir = (boton) => {
    for (const b of botones) {
      b.setAttribute("aria-checked", b === boton);
      b.tabIndex = b === boton ? 0 : -1;
    }
    alElegir(boton);
  };
  botones.forEach((b, i) => {
    b.onclick = () => elegir(b);
    b.onkeydown = (e) => {
      const salto = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!salto) return;
      e.preventDefault();
      const otro = botones[(i + salto + botones.length) % botones.length];
      elegir(otro);
      otro.focus();
    };
  });
  elegir(inicial);
}
const fondos = [...document.querySelectorAll("[data-fondo]")];
elegirUna(fondos, (b) => (opciones.fondo = b.dataset.fondo), fondos[0]);

function elegirMano(boton) {
  let real = boton.dataset.mano === "real";
  if (real && !manoReal) {
    try {
      manoReal = new ManoReal($("tres-real"));
    } catch (error) {
      console.error(error);
      $("sin-3d").hidden = false;
      real = false;
    }
  }
  opciones.mano = real ? "real" : "dedos";
  $("tres").hidden = real;
  $("tres-real").hidden = !real;
  localStorage.setItem("mano", boton.dataset.mano);
}
const manos3D = [...document.querySelectorAll("[data-mano]")];
elegirUna(manos3D, elegirMano, manos3D.find((b) => b.dataset.mano === localStorage.getItem("mano")) ?? manos3D[0]);

for (const b of document.querySelectorAll("[data-capa]")) {
  b.onclick = () => {
    opciones[b.dataset.capa] = !opciones[b.dataset.capa];
    b.setAttribute("aria-pressed", opciones[b.dataset.capa]);
  };
}

addEventListener("load", conectar); // lo de los demás ficheros tiene que estar listo antes
