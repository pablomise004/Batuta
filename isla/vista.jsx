// Lo que se ve de la mano: el recuadro de la cámara.
import { useEffect, useRef } from "react";

const DEDOS = [["pulgar", [0, 1, 2, 3, 4]], ["indice", [0, 5, 6, 7, 8]], ["corazon", [0, 9, 10, 11, 12]], ["anular", [0, 13, 14, 15, 16]], ["menique", [0, 17, 18, 19, 20]]];
const color = (nombre) => getComputedStyle(document.documentElement).getPropertyValue("--" + nombre).trim();
let tintas = null;

const COLAS = [140, 230, 340]; // milisegundos que se retrasa cada gota de la estela

// ── La mano en 3D, la misma del visor, puesta en su sitio dentro de la cámara ──

let real = null; // una sola para siempre: cada una ocupa memoria de la tarjeta gráfica
function pintar3D(g, m, W, H, ahora) {
  if (real === false) return false;
  try {
    real ??= new ManoReal(document.createElement("canvas")); // de mano.js
    const lado = H > 200 ? 256 : 160;
    if (real.lienzo.width !== lado) real.lienzo.width = real.lienzo.height = lado;
    // Cuánto mide la palma en el recuadro: comparando lo que se ve con sus medidas de verdad
    let visto = 0, medido = 0;
    for (const [a, b] of [[0, 5], [0, 9], [0, 17], [5, 17]]) {
      visto += Math.hypot((m.puntos[a][0] - m.puntos[b][0]) * W, (m.puntos[a][1] - m.puntos[b][1]) * H);
      medido += Math.hypot(m.mundo[a][0] - m.mundo[b][0], m.mundo[a][1] - m.mundo[b][1]);
    }
    const palma = (visto / medido) * Math.hypot(...m.mundo[0].map((v, k) => v - m.mundo[9][k]));
    const suave = ahora - real.postura.t > 500 ? 1 : 0.25;
    real.palma = (real.palma ?? palma) + (palma - (real.palma ?? palma)) * suave;
    real.dibujar(m, 0, ahora);
    // El centro de su dibujo cae un poco por encima del nudillo del corazón
    const mitad = real.ALTO * real.palma;
    g.drawImage(real.lienzo, m.puntos[9][0] * W - mitad, m.puntos[9][1] * H - 0.1 * real.palma - mitad, mitad * 2, mitad * 2);
    return true;
  } catch (error) {
    console.error(error);
    real = false; // sin tarjeta gráfica se quedan los dedos de colores
    return false;
  }
}

/** En la isla minimizada la mano se vería diminuta: se amplía, y se coloca según lo que le queda de cámara. */
function ampliar(lienzo, m, mapa) {
  const { width: W, height: H } = lienzo, p = m.puntos;
  const palma = Math.hypot((p[9][0] - p[0][0]) * W, (p[9][1] - p[0][1]) * H, (p[17][0] - p[5][0]) * W, (p[17][1] - p[5][1]) * H);
  const k = (0.5 * H) / Math.max(palma, 1);
  lienzo.aumento = lienzo.aumento ? lienzo.aumento + (k - lienzo.aumento) * 0.1 : k; // despacio, para que no palpite
  const [x, y] = [0.2 + mapa[0] * 0.6, 0.48 + mapa[1] * 0.2];
  return { ...m, puntos: p.map((q) => [x + (q[0] - p[9][0]) * lienzo.aumento, y + (q[1] - p[9][1]) * lienzo.aumento, ...q.slice(2)]) };
}

function pintar(lienzo, e, foto, modo, mini) {
  tintas ??= Object.fromEntries(DEDOS.map(([d]) => [d, color(d)]));
  const g = lienzo.getContext("2d"), { width: W, height: H } = lienzo;
  g.clearRect(0, 0, W, H);
  if (foto && (modo === "camara" || modo === "tenue")) {
    g.globalAlpha = modo === "tenue" ? 0.32 : 1;
    g.drawImage(foto, 0, 0, W, H);
    g.globalAlpha = 1;
  }
  g.lineCap = g.lineJoin = "round";
  const linea = (puntos, tinta, grosor) => {
    g.strokeStyle = tinta;
    g.lineWidth = grosor;
    g.beginPath();
    puntos.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y)));
    g.stroke();
  };
  const cerca = mini && e.mapa && (modo === "mano" || modo === "3d");
  for (let m of e.manos ?? []) {
    if (cerca && !m.principal) continue;
    if (cerca) m = ampliar(lienzo, m, e.mapa);
    const p = m.puntos.map(([x, y]) => [x * W, y * H]);
    const grosor = Math.max(3, Math.hypot(p[9][0] - p[0][0], p[9][1] - p[0][1]) * 0.1);
    g.globalAlpha = !m.principal ? 0.35 : e.pausado ? 0.5 : 1;
    if (modo === "3d" && m.principal && pintar3D(g, m, W, H, performance.now())) continue;
    if (modo === "camara") for (const [, i] of DEDOS) linea(i.map((n) => p[n]), "rgb(0 0 0 / 0.45)", grosor * 1.7);
    linea([5, 9, 13, 17].map((n) => p[n]), "#8d8d8d", grosor * 0.8);
    for (const [d, i] of DEDOS) linea(i.map((n) => p[n]), tintas[d], m.dedos[d].estirado ? grosor * 1.15 : grosor * 0.7);
  }
  g.globalAlpha = 1;
}

/** Dónde está la mano dentro de la cámara: con la imagen, los dedos de colores, la mano en 3D o un punto. */
export function Recuadro({ e, foto, modo, grande, mini }) {
  const lienzo = useRef(null);
  const ultimo = useRef([0.5, 0.5]);
  if (e.mapa) ultimo.current = e.mapa;
  const [u, v] = ultimo.current;
  const [ancho, alto] = mini ? [64, 36] : grande ? [224, 126] : [128, 72];
  const orilla = mini ? 8 : 12, fino = mini ? 4 : 2; // en pequeño, más puntos por píxel
  useEffect(() => {
    if (lienzo.current) pintar(lienzo.current, e, foto.current, modo, mini);
  }, [e, modo, grande, mini]);

  const sitio = `translate(${orilla + u * (ancho - 2 * orilla)}px, ${orilla + v * (alto - 2 * orilla)}px)`;
  const mueve = e.mapa && e.gesto !== "palma" && !e.congelado && !e.pausado;
  // Lo que queda de cámara hacia el lado más cercano, cuando ya es poco
  const queda = Math.round(Math.min(u, 1 - u) * 100);
  return (
    <div className={`recuadro ${modo} ${mini ? "chico" : ""}`} style={{ width: ancho, height: alto }} role="img" aria-label={e.mapa ? `Queda un ${queda} % de cámara` : "Sin mano"}>
      {modo !== "punto" && <canvas ref={lienzo} width={ancho * fino} height={alto * fino} />}
      <div className="charco">
        {Object.entries(e.aviso?.bordes ?? {}).map(([lado, fuerza]) => <i key={lado} className={`orilla ${lado}`} style={{ "--fuera": `${(1 - fuerza) * 115}%` }} />)}
        {modo === "punto" && [0, ...COLAS].map((ms, i) => (
          <i key={ms} className={`dedo ${mueve ? "mueve" : ""}`}
            style={{ transform: `${sitio} scale(${1 - i * 0.16})`, opacity: e.mapa ? 1 : 0.35, transitionDuration: `${ms || 70}ms, 160ms, 160ms` }} />
        ))}
      </div>
      {!mini && <span className={`cifra ${e.mapa && queda <= 20 ? "ve" : ""}`} style={u > 0.5 ? { left: 8 } : { right: 8 }}>{queda} %</span>}
    </div>
  );
}
