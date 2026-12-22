"use strict";

// Dibujos de la leyenda. Cada dedo es una línea de tres puntos; los que hacen el gesto van en su
// color (el mismo que en la cámara) y, si hay movimiento, se abren y se cierran solos.

const MANO = {
  palma: "M44 78 L46 58 L60 56 L70 62 L68 80 L60 90 L50 90 Z",
  estirado: {
    pulgar: [[43, 78], [31, 67], [20, 56]],
    indice: [[43, 54], [40, 34], [38, 15]],
    corazon: [[52, 51], [52, 30], [52, 10]],
    anular: [[61, 53], [64, 33], [66, 15]],
    menique: [[69, 59], [75, 44], [79, 30]],
  },
  doblado: {
    pulgar: [[43, 78], [38, 68], [52, 66]],
    indice: [[43, 54], [42, 46], [44, 62]],
    corazon: [[52, 51], [52, 43], [53, 61]],
    anular: [[61, 53], [61, 45], [61, 62]],
    menique: [[69, 59], [70, 52], [68, 67]],
  },
  pinza: {
    indice: { indice: [[43, 54], [30, 40], [21, 50]], pulgar: [[43, 78], [28, 70], [20, 55]] },
    corazon: { corazon: [[52, 51], [38, 33], [27, 45]], pulgar: [[43, 78], [30, 67], [26, 50]] },
    anular: { anular: [[61, 53], [48, 37], [34, 48]], pulgar: [[43, 78], [33, 68], [33, 53]] },
  },
};

// Hecho con la mano en 3D del banco de pruebas, vista desde un lado: de lo más lejano a lo más cercano
const GARRA = [
  ["dedo", "M95.7 54.8 L94.9 40.9 L91.9 36.7 L89.1 35.8"],
  ["mando", "M73.9 44.3 L73.6 48.5 L72.5 52.6 L70.8 56.4 L68.5 59.7 L65.7 62.4 L62.7 64.3 L59.5 65.3 L56.3 65.4 L45.7 62.8 L42.7 62.0 L39.9 60.3 L37.6 57.7 L35.9 54.5 L34.8 50.8 L34.5 46.8 L34.8 42.6 L35.9 38.5 L37.6 34.7 L39.9 31.4 L42.7 28.7 L45.7 26.8 L48.9 25.8 L52.1 25.7 L62.7 28.3 L65.7 29.2 L68.5 30.9 L70.8 33.4 L72.5 36.6 L73.6 40.3Z"],
  ["tapa", "M73.9 44.3 L73.6 40.3 L72.5 36.6 L70.8 33.4 L68.5 30.9 L65.7 29.2 L62.7 28.3 L59.5 28.4 L56.3 29.4 L53.2 31.3 L50.5 34.0 L48.2 37.3 L46.5 41.1 L45.4 45.2 L45.0 49.4 L45.4 53.4 L46.5 57.1 L48.2 60.3 L50.5 62.9 L53.2 64.6 L56.3 65.4 L59.5 65.3 L62.7 64.3 L65.7 62.4 L68.5 59.7 L70.8 56.4 L72.5 52.6 L73.6 48.5Z"],
  ["dedo", "M91.0 51.5 L86.7 33.7 L80.3 29.2 L75.7 29.9"],
  ["dedo", "M84.4 50.3 L77.4 31.2 L69.1 26.6 L63.3 27.2"],
  ["dedo", "M75.2 82.6 L63.5 67.9 L53.8 61.1 L50.1 62.4"],
  ["dedo", "M75.6 53.3 L66.3 37.1 L57.8 32.9 L51.3 33.3"],
  ["palma", "M79.5 108.9 L75.2 82.6 L75.6 53.3 L84.4 50.3 L91.0 51.5 L95.7 54.8 L88.9 107.3Z"],
];

// `fuera`: dedos estirados. `pinza`: dedo que se junta con el pulgar.
const LEYENDA = [
  { id: "mover", nombre: "Mover", como: "Estira solo el índice y mueve la mano.", fuera: ["indice"], color: ["indice"], flechas: "lados" },
  { id: "clic", nombre: "Clic", como: "Junta pulgar e índice y sepáralos.", pinza: "indice" },
  { id: "doble", nombre: "Doble clic", como: "Junta y separa dos veces seguidas. Abre carpetas.", pinza: "indice", veces: 2 },
  { id: "arrastrar", nombre: "Arrastrar", como: "Junta pulgar e índice, espera al aviso y mueve la mano.", pinza: "indice", quieta: true, flechas: "derecha" },
  { id: "derecho", nombre: "Clic derecho", como: "Abre la mano y junta pulgar y corazón un instante.", pinza: "corazon", fuera: ["indice", "anular", "menique"] },
  { id: "rueda", nombre: "Clic de rueda", como: "Abre la mano y junta el pulgar con el anular o el meñique un instante. Abre enlaces en otra pestaña.", pinza: "anular", fuera: ["indice", "corazon", "menique"] },
  { id: "scroll", nombre: "Scroll", como: "Estira índice y corazón. Si apuntan hacia arriba, sube; hacia abajo, baja, y cuanto más, más rápido. Hacia la pantalla, se para.", fuera: ["indice", "corazon"], color: ["indice", "corazon"], flechas: "alto" },
  { id: "volumen", nombre: "Volumen", como: "Pon la mano en garra, como agarrando una ruedecita, y gírala. A la derecha sube. Abre la mano para soltarla.", hecho: true, flechas: "giro" },
  { id: "recolocar", nombre: "Recolocar", como: "Abre la mano: el cursor espera mientras vuelves al centro.", fuera: ["indice", "corazon", "anular", "menique", "pulgar"] },
  { id: "pausa", nombre: "Pausa", como: "Mantén el puño un momento: se apaga todo. Repítelo para seguir.", fuera: [] },
  { id: "manos", nombre: "Dos manos", como: "Solo manda la derecha, salvo que en Ajustes elijas la izquierda o las dos.", fuera: ["indice"], color: ["indice"], otra: true },
];

const FLECHAS = {
  lados: "M18 24 H6 M11 19 L6 24 L11 29 M60 24 H72 M67 19 L72 24 L67 29",
  derecha: "M76 46 H94 M88 40 L94 46 L88 52",
  giro: "M20 20 Q2 47 20 74 M9 21 L20 19 L23 30 M9 73 L20 75 L23 64",
  alto: "M88 42 V20 M83 25 L88 20 L93 25 M88 54 V76 M83 71 L88 76 L93 71",
};

// Qué tarjeta se ilumina con cada gesto que reconoce el motor
const TARJETA = {
  apuntar: "mover", pinza_indice: "clic", arrastrar: "arrastrar", pinza_corazon: "derecho",
  perilla: "volumen", pinza_anular: "rueda", pinza_menique: "rueda", dos: "scroll", puno: "pausa", palma: "recolocar",
};

const camino = (puntos) => "M" + puntos.map((p) => p.join(" ")).join(" L");
const SVG = "http://www.w3.org/2000/svg";

function crearSvg(tipo, atributos, padre) {
  const nodo = document.createElementNS(SVG, tipo);
  for (const [k, v] of Object.entries(atributos)) nodo.setAttribute(k, v);
  padre.append(nodo);
  return nodo;
}

function dibujarGesto(g) {
  if (g.otra) {
    const delante = dibujarGesto({ ...g, otra: false });
    const detras = dibujarGesto({ fuera: ["pulgar", "indice", "corazon", "anular", "menique"] });
    const juntar = (svg, atributos) => crearSvg("g", atributos, delante).append(...svg);
    const suyos = [...delante.childNodes];
    juntar([...detras.childNodes], { transform: "translate(-12 14) scale(.7)", opacity: 0.4 });
    juntar(suyos, { transform: "translate(40 14) scale(.7)" });
    return delante;
  }
  const svg = document.createElementNS(SVG, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("class", "mano");
  svg.setAttribute("aria-hidden", "true");
  if (g.hecho) {
    for (const [clase, d] of GARRA) {
      if (clase === "dedo") crearSvg("path", { d, class: "borde" }, svg);
      crearSvg("path", { d, class: clase }, svg);
    }
    crearSvg("path", { d: FLECHAS[g.flechas], class: "flecha" }, svg);
    return svg;
  }
  const fuera = g.fuera ?? [];
  const movibles = g.pinza ? ["pulgar", g.pinza] : [];
  // `hueco`: los dedos de la pinza no llegan a tocarse
  const apartar = (puntos, dedo) => puntos.map(([x, y], i) => [x, y + (dedo === "pulgar" ? 1 : -0.5) * (g.hueco ?? 0) * (i / 2)]);
  const sitio = (dedo) =>
    movibles.includes(dedo)
      ? apartar(MANO.pinza[g.pinza][dedo], dedo)
      : MANO[fuera.includes(dedo) ? "estirado" : "doblado"][dedo];

  const dedo = (nombre) => {
    const destacado = movibles.includes(nombre) || g.color?.includes(nombre);
    const cerrado = camino(sitio(nombre));
    // Un borde del color del fondo separa unos dedos de otros
    for (const clase of ["borde", "dedo"]) {
      const linea = crearSvg("path", { d: cerrado, class: clase }, svg);
      if (clase === "dedo" && destacado) linea.style.stroke = `var(--${nombre})`;
      if (movibles.includes(nombre) && !g.quieta) animar(linea, nombre, cerrado, g);
    }
  };
  // Primero los estirados (detrás), luego la palma y encima los doblados
  const todos = ["menique", "anular", "corazon", "indice", "pulgar"];
  const detras = todos.filter((d) => fuera.includes(d) && !movibles.includes(d));
  detras.forEach(dedo);
  crearSvg("path", { d: MANO.palma, class: "palma" }, svg);
  todos.filter((d) => !detras.includes(d)).forEach(dedo);
  if (g.flechas) crearSvg("path", { d: FLECHAS[g.flechas], class: "flecha" }, svg);
  return svg;
}

function animar(linea, nombre, cerrado, g) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const abierto = { d: `path("${camino(MANO.estirado[nombre])}")` };
  const junto = { d: `path("${cerrado}")` };
  const pasos =
    g.veces === 2
      ? [[abierto, 0], [abierto, 0.25], [junto, 0.35], [junto, 0.4], [abierto, 0.5], [junto, 0.6], [junto, 0.65], [abierto, 0.75], [abierto, 1]]
      : [[abierto, 0], [abierto, 0.3], [junto, 0.45], [junto, 0.6], [abierto, 0.75], [abierto, 1]];
  linea.animate(
    pasos.map(([forma, offset]) => ({ ...forma, offset, easing: "ease-in-out" })),
    { duration: g.veces === 2 ? 2400 : 2200, iterations: Infinity },
  );
}

const tarjetas = {};
const cajaLeyenda = document.getElementById("leyenda"); // en la página de grabar no está
for (const g of cajaLeyenda ? LEYENDA : []) {
  const li = document.createElement("li");
  const texto = document.createElement("div");
  texto.innerHTML = `<b>${g.nombre}</b><p>${g.como}</p>`;
  li.append(dibujarGesto(g), texto);
  cajaLeyenda.append(li);
  tarjetas[g.id] = li;
}

/** La llama el visor en cada fotograma: ilumina la tarjeta del gesto que estás haciendo. */
function iluminarLeyenda(gesto, situacion, pausado) {
  // En pausa solo funciona el puño, así que solo se ilumina ese
  const activa = pausado ? "pausa" : situacion === "relevo" ? "manos" : situacion === "doble" ? "doble" : TARJETA[gesto];
  for (const [id, li] of Object.entries(tarjetas)) li.classList.toggle("activa", id === activa);
}
