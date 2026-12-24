"use strict";

// Lo que gasta Batuta, cómo ahorra y lo que le ha pasado. Usa $, cifra y color de visor.js, que le pasa lo que llega.

const PARTES = [
  { id: "motor", nombre: "El motor", que: "Mira la cámara, entiende los gestos y mueve el ratón", tinta: "indice" },
  { id: "ventana", nombre: "La isla y las carpetas", que: "Lo que dibuja en tu escritorio", tinta: "corazon" },
  { id: "oido", nombre: "El oído", que: "Espera a que digas «Oye Windows»", tinta: "acento" },
  { id: "musica", nombre: "La música", que: "Sabe qué está sonando y en qué punto va", tinta: "anular" },
];
const CADA = 2, CUANTAS = 150; // segundos entre medidas, y las que se enseñan: cinco minutos
const medidas = [];
let mirando = null; // qué medida señala el puntero
let diario = [];

const megas = (b) => (b >= 1e9 ? `${cifra(b / 2 ** 30, 1)} GB` : `${cifra(b / 2 ** 20)} MB`);
const suma = (m, que) => PARTES.reduce((n, p) => n + (m[p.id]?.[que] ?? 0), 0);

$("s-partes").append(...PARTES.map((p) => {
  const li = document.createElement("li");
  li.style.setProperty("--color", color(p.tinta));
  li.innerHTML = `<i></i><span>${p.nombre}</span><b>–</b><small>${p.que}</small>`;
  p.fila = li;
  return li;
}));

function recibirSalud({ gasto, sucesos }) {
  medidas.push({ ...gasto, hora: Date.now() });
  if (medidas.length > CUANTAS) medidas.shift();
  if (JSON.stringify(sucesos) !== JSON.stringify(diario)) ponerDiario(sucesos);
  dibujarSalud();
}

function dibujarSalud() {
  const papel = $("s-grafica"), W = papel.clientWidth, H = papel.clientHeight, k = devicePixelRatio;
  if (!W || !medidas.length) return;
  const m = medidas[mirando ?? medidas.length - 1] ?? medidas.at(-1), ahora = medidas.at(-1);
  $("s-cpu").textContent = cifra(suma(ahora, "cpu"), 1);
  $("s-texto").textContent = `Y ${megas(suma(ahora, "memoria"))} de memoria. Medido ahora mismo, sumando todo lo que Batuta tiene abierto.`;
  $("s-punto").textContent = mirando === null ? "" : `${new Date(m.hora).toLocaleTimeString("es-ES")}: ${cifra(suma(m, "cpu"), 1)} %`;
  for (const p of PARTES) p.fila.querySelector("b").textContent = m[p.id] ? `${cifra(m[p.id].cpu, 1)} % · ${megas(m[p.id].memoria)}` : "cerrado";

  if (papel.width !== Math.round(W * k)) [papel.width, papel.height] = [Math.round(W * k), Math.round(H * k)];
  const c = papel.getContext("2d");
  c.setTransform(k, 0, 0, k, 0, 0);
  c.clearRect(0, 0, W, H);
  const tope = [2, 5, 10, 25, 50, 100].find((t) => t >= Math.max(...medidas.map((m) => suma(m, "cpu"))) * 1.1) ?? 100;
  const ARRIBA = 24, x = (i) => W - ((medidas.length - 1 - i) / (CUANTAS - 1)) * W, y = (v) => H - 1 - (v / tope) * (H - 1 - ARRIBA);
  c.font = '13px Geist, "Segoe UI", sans-serif';
  c.fillStyle = color("texto2");
  c.strokeStyle = "#303030";
  for (const v of [tope, tope / 2, 0]) {
    c.beginPath();
    c.moveTo(0, y(v));
    c.lineTo(W, y(v));
    c.stroke();
    if (v) c.fillText(`${cifra(v, v % 1 ? 1 : 0)} %`, 0, y(v) - 7);
  }
  // Una capa sobre otra, con una raya del fondo entre medias
  const base = medidas.map(() => 0);
  for (const p of PARTES) {
    const antes = [...base];
    medidas.forEach((m, i) => (base[i] += m[p.id]?.cpu ?? 0));
    c.fillStyle = color(p.tinta);
    c.beginPath();
    medidas.forEach((_, i) => c.lineTo(x(i), y(base[i])));
    for (let i = medidas.length - 1; i >= 0; i--) c.lineTo(x(i), y(antes[i]));
    c.fill();
    c.strokeStyle = color("fondo");
    c.lineWidth = 1.5;
    c.beginPath();
    medidas.forEach((_, i) => c.lineTo(x(i), y(base[i])));
    c.stroke();
  }
  if (mirando !== null) {
    c.strokeStyle = color("texto");
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(x(mirando), ARRIBA);
    c.lineTo(x(mirando), H);
    c.stroke();
  }
}
$("s-grafica").onpointermove = (ev) => {
  const i = Math.round(medidas.length - 1 - (1 - ev.offsetX / ev.target.clientWidth) * (CUANTAS - 1));
  mirando = medidas[i] ? i : null;
  dibujarSalud();
};
$("s-grafica").onpointerleave = () => { mirando = null; dibujarSalud(); };

/** Con qué marcha va ahora mismo: la llama visor.js con cada estado. */
let marchaAntes = "";
function ponerMarcha(e) {
  const marcha = e.camara !== "encendida" ? "apagada" : e.pausado ? "pausa" : e.manos?.some((m) => m.principal) ? "mano" : "sola";
  if (marcha === marchaAntes) return;
  marchaAntes = marcha;
  for (const li of $("s-marchas").children) li.classList.toggle("esta", li.dataset.marcha === marcha);
}

// ── El diario ──

const CLASES = { fallo: "malo", abre: "abre", cierra: "cierra" };
function cuando(texto) {
  const d = new Date(texto.replace(" ", "T")), hoy = new Date();
  const hora = d.toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === hoy.toDateString() ? `Hoy, ${hora}` : `${d.toLocaleDateString("es-ES", { day: "numeric", month: "short" })}, ${hora}`;
}
function ponerDiario(sucesos) {
  diario = sucesos;
  $("s-copiar").disabled = !sucesos.length;
  $("s-diario").replaceChildren(...(sucesos.length ? sucesos.map((s) => {
    const li = Object.assign(document.createElement("li"), { className: CLASES[s.tipo] ?? "" });
    li.append(Object.assign(document.createElement("time"), { textContent: cuando(s.cuando) }), Object.assign(document.createElement("p"), { textContent: s.texto }));
    return li;
  }) : [Object.assign(document.createElement("li"), { className: "vacio", textContent: "Aún no ha pasado nada que contar." })]));
}
$("s-copiar").onclick = async () => {
  await navigator.clipboard.writeText(diario.map((s) => `${s.cuando}\t${s.tipo}\t${s.texto}`).join("\n"));
  $("s-copiar").textContent = "Copiado";
  setTimeout(() => ($("s-copiar").textContent = "Copiar todo"), 1500);
};
