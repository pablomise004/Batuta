"use strict";

// Las seis páginas de «Por dentro»: cuál se ve, la raya del menú, y las cinco líneas de colores de la portada y de la voz.
// Lo que no se está viendo no se dibuja, ni se le pide a Batuta. Usa $, mandar y DEDOS de visor.js.

const hojas = [...document.querySelectorAll("[data-pagina]")];
const enlaces = [...document.querySelectorAll("nav a")];
let pagina = "mano";

/** Si se está viendo la cámara. */
function miro() {
  return pagina === "mano" && !document.hidden;
}
function avisarSiMiro() {
  mandar({ mirar: miro() });
  if (miro()) animarMano();
}

function ponerRaya() {
  const a = enlaces.find((a) => a.hasAttribute("aria-current"));
  document.querySelector(".raya").style.transform = `translateX(${a.offsetLeft + 12}px) scaleX(${(a.offsetWidth - 24) / 100})`;
}

function irA() {
  const pide = location.hash.slice(1);
  pagina = hojas.some((h) => h.dataset.pagina === pide) ? pide : pide === "claves" ? "voz" : "mano";
  document.body.dataset.pagina = pagina;
  for (const h of hojas) h.hidden = h.dataset.pagina !== pagina;
  for (const a of enlaces) a.toggleAttribute("aria-current", a.hash === "#" + pagina);
  document.title = `${enlaces.find((a) => a.hasAttribute("aria-current")).textContent} · Batuta por dentro`;
  scrollTo(0, 0);
  ponerRaya();
  avisarSiMiro();
  tocarPentagrama();
  dibujarSalud();
}
addEventListener("hashchange", irA);
addEventListener("resize", () => { ponerRaya(); tocarPentagrama(); dibujarSalud(); });
addEventListener("scroll", () => document.querySelector(".cabecera").classList.toggle("bajada", scrollY > 4), { passive: true });
document.addEventListener("visibilitychange", () => { avisarSiMiro(); tocarPentagrama(); });
document.fonts.ready.then(ponerRaya);

// ── Las olas de la portada: una por dedo, del pulgar (detrás) al meñique ──

$("olas").innerHTML = DEDOS.map((d, i) => {
  const ANCHO = 1200, alto = 40 + i * 34;
  // El dibujo se repite dos veces y se desliza medio: no se nota el salto
  const y = (x) => {
    const a = (x / ANCHO) * Math.PI * 2;
    return alto + (15 - i) * Math.sin(a * (1 + (i % 2)) + i * 1.9) + 6 * Math.sin(a * 3 + i);
  };
  const puntos = Array.from({ length: 121 }, (_, n) => `${n * 20} ${y(n * 20).toFixed(1)}`);
  return `<svg viewBox="0 0 2400 240" preserveAspectRatio="none" style="--dura:${46 - i * 6}s"><path d="M0 240 L${puntos.join(" L")} L2400 240Z" fill="color-mix(in oklab, ${d.color} ${38 + i * 5}%, #181818)"/></svg>`;
}).join("");

// ── El pentagrama de la voz: se mueve con lo fuerte que suenas ──

const VIVAS = { oyendo: 1, hablando: 0.55, pensando: 0.3, pregunta: 0.12, cuenta: 0.12, espera: 0.05 };
const cuerda = { que: "apagada", nivel: 0, alto: 0, va: 0, antes: 0 };

/** Cada vez que cambia algo de la voz: la llama habla.js. */
function escucharVoz(v) {
  cuerda.que = v.que;
  cuerda.nivel = v.nivel ?? 0;
  tocarPentagrama();
}
function tocarPentagrama() {
  cuerda.va ||= requestAnimationFrame(pintarPentagrama);
}
function pintarPentagrama(ahora) {
  cuerda.va = 0;
  const papel = $("pentagrama"), W = papel.clientWidth, H = papel.clientHeight, k = devicePixelRatio;
  if (!W || document.hidden) return;
  if (papel.width !== Math.round(W * k)) [papel.width, papel.height] = [Math.round(W * k), Math.round(H * k)];
  const c = papel.getContext("2d");
  c.setTransform(k, 0, 0, k, 0, 0);
  c.clearRect(0, 0, W, H);
  const viva = VIVAS[cuerda.que] ?? 0;
  const pide = cuerda.que === "oyendo" ? 0.08 + Math.min(cuerda.nivel, 1) * 0.92 : viva;
  const lapso = Math.min(ahora - cuerda.antes, 50);
  cuerda.antes = ahora;
  cuerda.alto += (pide - cuerda.alto) * (1 - Math.exp(-lapso / 90));
  const quieta = matchMedia("(prefers-reduced-motion: reduce)").matches;
  c.lineWidth = 3;
  c.lineCap = "round";
  DEDOS.forEach((d, i) => {
    const base = (H / 6) * (i + 1), t = quieta ? 0 : ahora / (520 + i * 70);
    c.strokeStyle = viva ? d.color : "#444";
    c.beginPath();
    for (let x = 0; x <= W + 6; x += 6) {
      const u = x / W, centro = Math.sin(Math.PI * Math.min(u, 1)) ** 2; // las puntas, atadas
      const y = base + cuerda.alto * centro * 30 * (Math.sin(u * (9 + i * 2) - t * 3 + i) * 0.7 + Math.sin(u * (21 - i * 3) + t * 2) * 0.3);
      x ? c.lineTo(x, y) : c.moveTo(x, y);
    }
    c.stroke();
  });
  if (!quieta && (viva > 0.05 || Math.abs(cuerda.alto - pide) > 0.004)) tocarPentagrama();
}

irA();
