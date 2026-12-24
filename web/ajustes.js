"use strict";

// Los dibujos de los ajustes: cada uno enseña lo que cambia, con el valor puesto. Usa $ y crearSvg.

const tintas = { mano: "var(--indice)", pulgar: "var(--pulgar)", cursor: "var(--acento)", gris: "#5c5c5c" };
const parado = matchMedia("(prefers-reduced-motion: reduce)");
const mover = (nodo, pasos, dura, mas = {}) => parado.matches || nodo.animate(pasos, { duration: dura, iterations: Infinity, easing: "cubic-bezier(0.65, 0, 0.35, 1)", ...mas });
// Un temblor de mano, siempre el mismo
const PULSO = Array.from({ length: 46 }, (_, i) => 42 + Math.sin(i / 7) * 17 + Math.sin(i * 2.3) * 5 + Math.sin(i * 4.1) * 4);

const DIBUJOS = {
  /** Arriba, lo que se mueve la mano; abajo, lo que corre el cursor. */
  sensibilidad(caja, v) {
    const pista = (y, largo, tinta) => {
      crearSvg("path", { d: `M16 ${y}H${16 + largo}`, stroke: tinta, "stroke-width": 4, "stroke-linecap": "round", opacity: 0.3 }, caja);
      const punto = crearSvg("circle", { cx: 16, cy: y, r: 7, fill: tinta }, caja);
      mover(punto, [{ transform: "none" }, { transform: `translateX(${largo}px)` }], 1500, { direction: "alternate" });
      if (parado.matches) punto.setAttribute("cx", 16 + largo);
    };
    pista(28, 38, tintas.mano);
    pista(58, 38 * v, tintas.cursor);
  },
  /** Detrás, el pulso de la mano; delante, el camino del cursor. */
  suavidad(caja, v) {
    let y = PULSO[0];
    const suave = PULSO.map((p) => (y += (p - y) * (0.07 + 0.93 * (1 - v) ** 2.2)));
    const linea = (ys) => "M" + ys.map((y, i) => `${8 + i * 3} ${y.toFixed(1)}`).join(" L");
    crearSvg("path", { d: linea(PULSO), fill: "none", stroke: tintas.gris, "stroke-width": 2 }, caja);
    crearSvg("path", { d: linea(suave), fill: "none", stroke: tintas.cursor, "stroke-width": 4, "stroke-linecap": "round", "stroke-linejoin": "round" }, caja);
  },
  /** Los dos dedos se acercan hasta donde ya cuenta como clic. */
  firmeza(caja, v) {
    const hueco = 30 - v * 27;
    const dedo = (lado, tinta) => {
      const c = crearSvg("circle", { cx: 75 + lado * (hueco / 2 + 11), cy: 42, r: 11, fill: tinta }, caja);
      mover(c, [{ transform: `translateX(${lado * (44 - hueco / 2)}px)`, offset: 0 }, { transform: "none", offset: 0.55 }, { transform: "none", offset: 0.75 }, { transform: `translateX(${lado * (44 - hueco / 2)}px)`, offset: 1 }], 2400);
    };
    const onda = crearSvg("circle", { cx: 75, cy: 42, r: 32, fill: "none", stroke: tintas.cursor, "stroke-width": 3, opacity: 0 }, caja);
    onda.style.transformOrigin = "75px 42px";
    mover(onda, [{ opacity: 0, transform: "scale(0.5)", offset: 0 }, { opacity: 0, transform: "scale(0.5)", offset: 0.54 }, { opacity: 1, transform: "scale(0.7)", offset: 0.58 }, { opacity: 0, transform: "scale(1)", offset: 0.8 }, { opacity: 0, transform: "scale(1)", offset: 1 }], 2400, { easing: "linear" });
    dedo(-1, tintas.pulgar);
    dedo(1, tintas.mano);
  },
  /** El aro tarda en llenarse lo mismo que hay que esperar; entonces se lleva el cuadro. */
  arrastre(caja, v) {
    const dura = (v + 1.6) * 1000, lleno = (v * 1000) / dura, largo = 2 * Math.PI * 16;
    const grupo = crearSvg("g", {}, caja);
    crearSvg("rect", { x: 29, y: 33, width: 18, height: 18, rx: 5, fill: tintas.cursor }, grupo);
    crearSvg("circle", { cx: 38, cy: 42, r: 16, fill: "none", stroke: "#3a3a3a", "stroke-width": 4 }, grupo);
    const aro = crearSvg("circle", { cx: 38, cy: 42, r: 16, fill: "none", stroke: tintas.mano, "stroke-width": 4, "stroke-dasharray": largo, transform: "rotate(-90 38 42)" }, grupo);
    mover(aro, [{ strokeDashoffset: largo, offset: 0 }, { strokeDashoffset: 0, offset: lleno }, { strokeDashoffset: 0, offset: 1 }], dura, { easing: "linear" });
    mover(grupo, [{ transform: "none", opacity: 1, offset: 0 }, { transform: "none", offset: lleno, easing: "cubic-bezier(0.65, 0, 0.35, 1)" }, { transform: "translateX(74px)", opacity: 1, offset: 0.9 }, { transform: "translateX(74px)", opacity: 0, offset: 1 }], dura, { easing: "linear" });
  },
  /** Una página que corre. */
  scroll(caja, v) {
    const hoja = crearSvg("svg", { x: 45, y: 12, width: 60, height: 60, viewBox: "0 0 60 60" }, caja);
    crearSvg("rect", { width: 60, height: 60, rx: 9, fill: "#2c2c2c" }, hoja);
    const texto = crearSvg("g", {}, hoja);
    for (let i = 0; i < 12; i++) crearSvg("path", { d: `M10 ${8 + i * 10}H${[50, 42, 36][i % 3]}`, stroke: i % 3 ? "#777" : tintas.cursor, "stroke-width": 4, "stroke-linecap": "round" }, texto);
    mover(texto, [{ transform: "none" }, { transform: "translateY(-60px)" }], 3200 / v, { easing: "linear" });
  },
};

/** La llama visor.js cada vez que cambia el valor. */
function dibujarAjuste(id, valor) {
  const caja = $("d-" + id);
  caja.replaceChildren();
  DIBUJOS[id](caja, valor);
}
