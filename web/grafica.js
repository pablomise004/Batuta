"use strict";

// Lo que Batuta lee de tu mano, dibujado según pasa: la altura de los dedos y lo que hace la página, lo cerca que
// está cada dedo del pulgar, o lo cerrada que está la mano y el volumen. Usa $, color, cifra, GESTOS y PINZAS de visor.js.

const VENTANA = 12000; // milisegundos a la vista
const MODO = { dos: "scroll", pinza_indice: "clics", pinza_corazon: "clics", pinza_anular: "clics", pinza_menique: "clics", arrastrar: "clics", perilla: "volumen" };
const VISTAS = {
  scroll: {
    texto: "Si los dedos se mueven de golpe, la página los sigue. Despacio no hace nada: es que vuelves a tu postura.",
    leyenda: [["Altura de los dedos", "indice"], ["De dónde salieron", "corazon"], ["Lo que se mueve la página", "menique"]],
  },
  clics: {
    texto: "Lo separado que está cada dedo del pulgar. Por debajo de la raya es que se tocan.",
    leyenda: PINZAS.map((d) => [d.nombre, d.id]),
  },
  volumen: {
    texto: "Lo abierta que está la mano. Por debajo de la raya agarra la ruedecita, y girarla mueve el volumen.",
    leyenda: [["Mano abierta", "pulgar"], ["Volumen", "anular"]],
  },
};

const muestras = [], marcas = [];
let elegida = localStorage.getItem("grafica") ?? "sola";
let vista = VISTAS[elegida] ? elegida : "scroll";
let parada = null; // el momento en el que se ha parado
let raton = null; // dónde está el puntero sobre la gráfica

/** Una lectura nueva: la llama visor.js con cada estado que llega. */
function apuntarLectura(e) {
  const m = e.manos?.find((m) => m.principal);
  if (parada || !e.scroll) return;
  const t = performance.now();
  const gesto = e.pausado ? "En pausa" : m ? GESTOS[e.gesto][0] : "Sin mano";
  muestras.push({
    t, gesto, dos: e.gesto === "dos", altura: m ? e.scroll.altura : null, centro: e.scroll.activo ? e.scroll.centro : null,
    pagina: e.scroll.velocidad, pinzas: m ? PINZAS.map((d) => m.pinzas[d.id]) : null, umbral: e.umbrales?.[0],
    garra: m ? e.garra : null, volumen: e.volumen,
  });
  while (muestras[0].t < t - VENTANA - 1000) muestras.shift();
  while (marcas.length && marcas[0].t < t - VENTANA) marcas.shift();
  if (elegida === "sola" && MODO[e.gesto]) ponerVista(MODO[e.gesto]);
}

const apuntarClic = (boton) => parada || marcas.push({ t: performance.now(), boton });

function ponerVista(cual) {
  if (vista === cual && ponerVista.hecho) return;
  ponerVista.hecho = true;
  vista = cual;
  $("grafica-texto").textContent = VISTAS[cual].texto;
  $("grafica-leyenda").replaceChildren(...VISTAS[cual].leyenda.map(([nombre, tono]) => {
    const li = document.createElement("li");
    li.style.setProperty("--color", color(tono));
    li.append(nombre, document.createElement("b"));
    return li;
  }));
}

// ── Dibujo ──

const papel = $("grafica");
const c = papel.getContext("2d");
const LETRA = '13px "Segoe UI Variable Text", "Segoe UI", sans-serif';
let escala = null; // [abajo, arriba] de la altura de los dedos: cambia poco a poco para que no dé saltos

/** Una curva con huecos donde no hay dato. `tono` puede depender de cada lectura. */
function curva(datos, x, y, valor, tono, grosor = 2.5, aSaltos = false) {
  let antes = null;
  c.lineWidth = grosor;
  for (const d of datos) {
    const v = valor(d);
    const punto = v === null || v === undefined ? null : [x(d.t), y(v), d.t, v];
    if (punto && antes && punto[2] - antes[2] < 400 && !(aSaltos && punto[1] !== antes[1] && Math.abs(v - antes[3]) > 0.1)) {
      c.strokeStyle = typeof tono === "function" ? tono(d) : tono;
      c.beginPath();
      c.moveTo(antes[0], antes[1]);
      c.lineTo(punto[0], punto[1]);
      c.stroke();
    }
    antes = punto;
  }
}

function raya(y, ancho, texto) {
  c.strokeStyle = "#8a8a8a";
  c.lineWidth = 1.5;
  c.setLineDash([6, 5]);
  c.beginPath();
  c.moveTo(0, y);
  c.lineTo(ancho, y);
  c.stroke();
  c.setLineDash([]);
  c.fillStyle = color("texto2");
  c.textAlign = "left";
  c.fillText(texto, 10, y - 6);
}

function dibujarGrafica(ahora) {
  const W = papel.clientWidth, H = papel.clientHeight, k = devicePixelRatio;
  if (!W) return;
  if (papel.width !== Math.round(W * k) || papel.height !== Math.round(H * k)) [papel.width, papel.height] = [Math.round(W * k), Math.round(H * k)];
  c.setTransform(k, 0, 0, k, 0, 0);
  c.clearRect(0, 0, W, H);
  c.font = LETRA;
  c.textBaseline = "alphabetic";
  c.lineJoin = c.lineCap = "round";
  const fin = parada ?? ahora;
  const x = (t) => W - ((fin - t) / VENTANA) * W;
  const ARRIBA = 34;

  // Qué gesto había en cada momento
  const cambios = muestras.filter((d, i) => !i || d.gesto !== muestras[i - 1].gesto);
  let libre = -1;
  c.textAlign = "left";
  for (const [i, d] of cambios.entries()) {
    const hasta = cambios[i + 1] ? x(cambios[i + 1].t) : W;
    if (hasta < 0) continue;
    // El que ya venía de antes se queda escrito a la izquierda hasta que sale
    const px = Math.max(Math.round(x(d.t)) + 0.5, 0);
    c.strokeStyle = "#3d3d3d";
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(px, 0);
    c.lineTo(px, H);
    c.stroke();
    const ancho = c.measureText(d.gesto).width;
    if (px >= libre && hasta - px > 24) {
      c.fillStyle = color("texto2");
      c.fillText(d.gesto, px + 8, 18);
      libre = px + 18 + ancho;
    }
  }

  if (vista === "scroll") {
    const base = H - 42;
    const alturas = muestras.map((d) => d.altura).filter((v) => v !== null && v !== undefined);
    if (alturas.length) {
      let [min, max] = [Math.min(...alturas), Math.max(...alturas)];
      const falta = Math.max(1.6 - (max - min), 0) / 2; // quieta, que el temblor no parezca un terremoto
      [min, max] = [min - falta, max + falta];
      escala = escala ? [escala[0] + (min - escala[0]) * 0.08, escala[1] + (max - escala[1]) * 0.08] : [min, max];
      const y = (v) => base - 46 - ((v - escala[0]) / (escala[1] - escala[0])) * (base - 46 - ARRIBA);
      c.setLineDash([2, 5]);
      curva(muestras, x, y, (d) => d.centro, color("corazon"), 2, true);
      c.setLineDash([]);
      curva(muestras, x, y, (d) => d.altura, (d) => (d.dos ? color("indice") : "#6b6b6b"));
    }
    c.strokeStyle = "#4a4a4a";
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(0, base);
    c.lineTo(W, base);
    c.stroke();
    c.strokeStyle = color("menique");
    c.lineWidth = 2.5;
    c.beginPath();
    for (const d of muestras) {
      if (!d.pagina) continue;
      c.moveTo(x(d.t), base);
      c.lineTo(x(d.t), base - Math.max(-34, Math.min(34, d.pagina * 1.2)));
    }
    c.stroke();
    c.fillStyle = color("texto2");
    c.fillText("sube", 10, base - 8);
    c.fillText("baja", 10, base + 18);
  } else if (vista === "clics") {
    const y = (v) => H - 14 - (Math.min(v, 1.3) / 1.3) * (H - 14 - ARRIBA);
    const umbral = muestras.at(-1)?.umbral;
    if (umbral) raya(y(umbral), W, "clic");
    PINZAS.forEach((p, i) => curva(muestras, x, y, (d) => d.pinzas?.[i], p.color));
    for (const m of marcas) {
      c.fillStyle = COLOR_BOTON[m.boton];
      c.beginPath();
      c.roundRect(x(m.t) - 5, H - 14, 10, 10, 3);
      c.fill();
    }
  } else {
    const y = (v) => H - 14 - (Math.min(v, 2.4) / 2.4) * (H - 14 - ARRIBA);
    raya(y(1), W, "agarra");
    curva(muestras, x, y, (d) => d.garra, color("pulgar"));
    curva(muestras, x, (v) => H - 14 - (v / 100) * (H - 14 - ARRIBA), (d) => d.volumen, color("anular"), 3.5);
  }

  // Los valores de ahora, o los de donde señala el puntero
  let d = muestras.at(-1);
  if (raton !== null && muestras.length) {
    const t = fin - ((W - raton) / W) * VENTANA;
    d = muestras.reduce((a, b) => (Math.abs(b.t - t) < Math.abs(a.t - t) ? b : a));
    c.strokeStyle = color("texto");
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(x(d.t), 0);
    c.lineTo(x(d.t), H);
    c.stroke();
  }
  const por = (v) => (v === null || v === undefined ? "–" : `${cifra(v * 100)} %`);
  const valores = !d ? [] : vista === "scroll"
    ? [d.altura === null || d.centro === null ? "–" : `${cifra(Math.abs(d.altura - d.centro), 1)} palmas ${d.altura < d.centro ? "por debajo" : "por encima"}`, "", d.pagina ? `${d.pagina > 0 ? "sube" : "baja"}, ${cifra(Math.abs(d.pagina))} líneas/s` : "quieta"]
    : vista === "clics" ? PINZAS.map((_, i) => por(d.pinzas?.[i]))
    : [por(d.garra), d.volumen === null || d.volumen === undefined ? "–" : `${d.volumen} %`];
  [...$("grafica-leyenda").children].forEach((li, i) => {
    const texto = valores[i] ?? "–";
    if (li.lastChild.textContent !== texto) li.lastChild.textContent = texto;
  });
}

// ── Botones ──

const pestanas = document.querySelectorAll("[data-grafica]");
function elegirGrafica(cual) {
  elegida = cual;
  localStorage.setItem("grafica", cual);
  pestanas.forEach((b) => b.setAttribute("aria-checked", b.dataset.grafica === cual));
  ponerVista(VISTAS[cual] ? cual : vista);
}
pestanas.forEach((b) => (b.onclick = () => elegirGrafica(b.dataset.grafica)));
elegirGrafica(VISTAS[elegida] ? elegida : "sola");

$("grafica-parar").onclick = () => {
  parada = parada ? null : performance.now();
  if (!parada) muestras.length = marcas.length = 0;
  $("grafica-parar").textContent = parada ? "Seguir" : "Parar";
};
papel.onpointermove = (ev) => (raton = ev.offsetX);
papel.onpointerleave = () => (raton = null);

let aLaVista = true;
new IntersectionObserver(([e]) => (aLaVista = e.isIntersecting)).observe(papel);
(function pintarGrafica(ahora) {
  if (aLaVista && (ultimo.camara === "encendida" || parada)) dibujarGrafica(ahora);
  requestAnimationFrame(pintarGrafica);
})(performance.now());
