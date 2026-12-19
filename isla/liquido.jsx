// El fondo de la isla es líquido: las formas van en una capa con un filtro que desenfoca y luego
// sube mucho el contraste de la transparencia, y así lo que se acerca se funde y lo que se separa
// estira un hilo. El texto y los botones van encima, fuera de la capa, para que no se emborronen.
import { animate, motion, useReducedMotion, useTransform } from "framer-motion";
import { useEffect, useRef, useState } from "react";

export const ANCHO = 600; // el de la ventana
export const ARRIBA = 8;
export const PEGADA = -14; // minimizada: lo de arriba queda fuera de la pantalla, y parece que cuelga del marco
const ENCIMA = 24; // lo que la capa sobresale por arriba, para que el marco líquido también se funda
export const HUECO = 14; // con menos, las gotas no llegan a soltarse
export const BOTON = { ancho: 84, alto: 64 };

const matriz = (fuerza, corte) => `1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 ${fuerza} ${corte}`;

/** Los filtros, una sola vez en la página. */
export const Filtros = () => (
  <svg width="0" height="0" aria-hidden="true" style={{ position: "absolute" }}>
    <filter id="goma" x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
      <feGaussianBlur in="SourceGraphic" stdDeviation="7" result="b" />
      <feColorMatrix in="b" values={matriz(20, -9)} result="g" />
      <feComposite in="SourceGraphic" in2="g" operator="atop" result="forma" />
      <feMorphology in="g" operator="dilate" radius="1" result="mas" />
      <feColorMatrix in="mas" values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.13 0" result="canto" />
      <feMerge><feMergeNode in="canto" /><feMergeNode in="forma" /></feMerge>
    </filter>
    <filter id="goma-fina" x="-10%" y="-20%" width="120%" height="140%" colorInterpolationFilters="sRGB">
      <feGaussianBlur in="SourceGraphic" stdDeviation="3.5" result="b" />
      <feColorMatrix in="b" values={matriz(18, -8)} result="g" />
      <feComposite in="SourceGraphic" in2="g" operator="atop" />
    </filter>
  </svg>
);

/** Dónde va cada gota según lo que esté abierto. Cerradas, se esconden dentro de la isla. */
export function sitioDe(i, cuantas, abierto, alto, panel, mini) {
  if (mini) return { x: ANCHO / 2 - 8, y: 2, width: 16, height: 14 };
  const y = ARRIBA + alto + HUECO;
  if (abierto === "ajustes" && i === cuantas - 2) return { x: (ANCHO - panel.ancho) / 2, y, width: panel.ancho, height: panel.alto };
  const paso = BOTON.ancho + HUECO;
  const x = (ANCHO - (cuantas * paso - HUECO)) / 2 + i * paso;
  if (abierto === "botones") return { x, y, width: BOTON.ancho, height: BOTON.alto };
  return { x: ANCHO / 2 - 20 + (i - (cuantas - 1) / 2) * 22, y: ARRIBA + alto - 44, width: 40, height: 34 };
}

const SALPICA = [[-34, 15, 20], [6, 22, 30], [38, 13, 16]]; // dónde, de qué tamaño y hasta dónde cae

export function Fondo({ ancho, alto, caida, medida, abierto, panel, cuantas, encima, clic, carga, tono, mini }) {
  const quieto = useReducedMotion();
  const x = useTransform(ancho, (v) => (ANCHO - v) / 2);
  const base = (mini ? PEGADA : ARRIBA) + medida.height;
  // La capa mide lo justo, porque el filtro cuesta según lo grande que sea. Al cerrar espera a que acabe el movimiento.
  const hace = base + ENCIMA + 60 + (abierto === "ajustes" ? panel.alto + HUECO : abierto ? BOTON.alto + HUECO : 0);
  const [hondo, ahondar] = useState(hace);
  useEffect(() => {
    if (hace >= hondo) return void ahondar(hace);
    const espera = setTimeout(() => ahondar(hace), 900);
    return () => clearTimeout(espera);
  }, [hace]);
  const abre = abierto !== null;
  // Una gota que cuelga mientras mantienes un gesto: crece con la espera y se suelta al conseguirlo
  const cuelga = carga > 0.2 && !abre;
  const tam = cuelga ? 12 + carga * 14 : 14;
  return (
    <div className="capa" aria-hidden="true" style={{ top: -ENCIMA, height: Math.max(hondo, hace) }}><div style={{ transform: `translateY(${ENCIMA}px)` }}>
      {/* El marco de la pantalla: la isla cuelga de él y, al abrirse, se estira hasta soltarse */}
      <motion.i className="gota marco" initial={false}
        animate={mini ? { x: ANCHO / 2 - medida.width / 2 - 24, width: medida.width + 48, y: -18 } : { x: ANCHO / 2 - 60, width: 120, y: -34 }}
        transition={quieto ? { duration: 0 } : mini ? { type: "spring", stiffness: 300, damping: 26, delay: 0.06 } : { type: "spring", stiffness: 170, damping: 22, delay: 0.1 }} />
      {!quieto && clic && SALPICA.map(([dx, t, cae], i) => (
        <motion.i key={`${clic.id}-${i}`} className="gota redonda" style={{ width: t, height: t, background: clic.tono, x: ANCHO / 2 + dx - t / 2 }}
          initial={{ y: base - 26 }} animate={{ y: [base - 26, base + cae - t / 2, base - 26] }}
          transition={{ duration: 0.5, delay: i * 0.03, times: [0, 0.42, 1], ease: ["easeOut", "easeIn"] }} />
      ))}
      <motion.i className="gota redonda" style={{ background: tono }} initial={false}
        animate={{ x: ANCHO / 2 - tam / 2, y: cuelga ? base - 12 + carga * 20 : base - 30, width: tam, height: tam }}
        transition={quieto ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 24 }} />
      {Array.from({ length: cuantas }, (_, i) => {
        const panelSuyo = abierto === "ajustes" && i === cuantas - 2;
        const sitio = sitioDe(i, cuantas, abierto, medida.height, panel, mini);
        if (abierto === "botones" && encima === i) Object.assign(sitio, { x: sitio.x - 3, y: sitio.y - 3, width: sitio.width + 6, height: sitio.height + 6 });
        return (
          <motion.i key={i} className="gota" initial={false} animate={sitio}
            transition={quieto ? { duration: 0 } : abre
              ? { type: "spring", stiffness: panelSuyo ? 240 : 340, damping: panelSuyo ? 24 : 21, delay: abierto === "botones" && encima === null ? i * 0.035 : 0 }
              : { type: "spring", stiffness: 420, damping: 36 }} />
        );
      })}
      <motion.i className="gota" style={{ x, y: caida, width: ancho, height: alto }} />
    </div></div>
  );
}

/** Opciones con una gota que viaja a la elegida, y otra detrás que llega tarde. */
export function Opciones({ nombre, opciones, valor, alElegir }) {
  const caja = useRef(null), gota = useRef(null), cola = useRef(null);
  const quieto = useReducedMotion();
  const primera = useRef(true);
  useEffect(() => {
    const i = opciones.findIndex((o) => o.id === valor);
    const { offsetLeft: x, offsetWidth: width } = caja.current.querySelectorAll("button")[i];
    const salta = quieto || primera.current;
    primera.current = false;
    animate(gota.current, { x, width }, salta ? { duration: 0 } : { type: "spring", stiffness: 380, damping: 27 });
    animate(cola.current, { x: x + width / 2 - 14 }, salta ? { duration: 0 } : { type: "spring", stiffness: 130, damping: 17 });
  }, [valor]);
  const teclas = (ev) => {
    const salto = { ArrowRight: 1, ArrowLeft: -1 }[ev.key];
    if (!salto) return;
    const i = opciones.findIndex((o) => o.id === valor);
    const otra = (i + salto + opciones.length) % opciones.length;
    alElegir(opciones[otra].id);
    caja.current.querySelectorAll("button")[otra].focus();
  };
  return (
    <div className="opciones" role="radiogroup" aria-label={nombre} ref={caja} onKeyDown={teclas}>
      <div className="charco"><i ref={cola} className="cola" /><i ref={gota} className="elegida" /></div>
      {opciones.map((o) => (
        <button key={o.id} role="radio" aria-checked={o.id === valor} tabIndex={o.id === valor ? 0 : -1} onClick={() => alElegir(o.id)}>
          {o.dibujo}{o.texto}
        </button>
      ))}
    </div>
  );
}
