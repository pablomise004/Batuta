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
  agarre: {
    pulgar: [[43, 78], [31, 64], [42, 42]],
    indice: [[43, 54], [37, 38], [46, 30]],
    corazon: [[52, 51], [51, 33], [53, 26]],
    anular: [[61, 53], [65, 38], [60, 29]],
    menique: [[69, 59], [75, 47], [67, 35]],
  },
};

// `fuera`: dedos estirados. `pinza`: dedo que se junta con el pulgar.
const LEYENDA = [
  { id: "mover", nombre: "Mover", como: "Estira solo el índice y mueve la mano.", fuera: ["indice"], color: ["indice"], flechas: "lados" },
  { id: "clic", nombre: "Clic", como: "Junta pulgar e índice y sepáralos.", pinza: "indice" },
  { id: "doble", nombre: "Doble clic", como: "Junta y separa dos veces seguidas. Abre carpetas.", pinza: "indice", veces: 2 },
  { id: "arrastrar", nombre: "Arrastrar", como: "Junta pulgar e índice, espera al aviso y mueve la mano.", pinza: "indice", quieta: true, flechas: "derecha" },
  { id: "derecho", nombre: "Clic derecho", como: "Abre la mano y junta pulgar y corazón un instante.", pinza: "corazon", fuera: ["indice", "anular", "menique"] },
  { id: "rueda", nombre: "Clic de rueda", como: "Abre la mano y junta el pulgar con el anular o el meñique un instante. Abre enlaces en otra pestaña.", pinza: "anular", fuera: ["indice", "corazon", "menique"] },
  { id: "scroll", nombre: "Scroll", como: "Estira índice y corazón y súbelos o bájalos: los dedos solos o con la mano. Vuelve al centro para parar.", fuera: ["indice", "corazon"], color: ["indice", "corazon"], flechas: "alto" },
  { id: "volumen", nombre: "Volumen", como: "Junta los cinco dedos, como agarrando una ruedecita, y gira la mano. A la derecha sube.", agarre: true, fuera: ["indice", "corazon", "anular", "menique", "pulgar"], flechas: "giro" },
  { id: "recolocar", nombre: "Recolocar", como: "Abre la mano: el cursor espera mientras vuelves al centro.", fuera: ["indice", "corazon", "anular", "menique", "pulgar"] },
  { id: "pausa", nombre: "Pausa", como: "Mantén el puño un momento: se apaga todo. Repítelo para seguir.", fuera: [] },
  { id: "manos", nombre: "Dos manos", como: "Solo manda la derecha, salvo que en Ajustes elijas la izquierda o las dos.", fuera: ["indice"], color: ["indice"], otra: true },
];

const FLECHAS = {
  lados: "M18 24 H6 M11 19 L6 24 L11 29 M60 24 H72 M67 19 L72 24 L67 29",
  derecha: "M76 46 H94 M88 40 L94 46 L88 52",
  giro: "M30 15 A28 28 0 0 1 78 17 M79 8 L78 17 L69 16",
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
  const fuera = g.fuera ?? [];
  const movibles = g.pinza ? ["pulgar", g.pinza] : [];
  // `hueco`: los dedos de la pinza no llegan a tocarse
  const apartar = (puntos, dedo) => puntos.map(([x, y], i) => [x, y + (dedo === "pulgar" ? 1 : -0.5) * (g.hueco ?? 0) * (i / 2)]);
  const sitio = (dedo) =>
    movibles.includes(dedo)
      ? apartar(MANO.pinza[g.pinza][dedo], dedo)
      : MANO[g.agarre ? "agarre" : fuera.includes(dedo) ? "estirado" : "doblado"][dedo];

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
