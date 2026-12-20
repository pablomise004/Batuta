"use strict";

// La voz, en «Por dentro»: la clave de Groq, cómo contesta y qué ha pasado con las últimas órdenes.
// Usa $ y mandar de visor.js, que le pasa lo que llega.

const COMO_VA = {
  apagada: "Apagada: el micrófono está cerrado.",
  sin_clave: "Para empezar hace falta una clave de Groq. Es gratis.",
  sin_micro: "No me llega sonido. Mira si hay un micrófono, y si Windows deja usarlo en Privacidad, Micrófono.",
  sin_idioma: "A este Windows le falta el reconocimiento de voz en español. Se añade en Configuración, Hora e idioma, Voz.",
  espera: "Di «Oye Windows» y lo que quieras.",
  oyendo: "Te escucho…",
  pensando: "Pensando…",
  hablando: "Contestando…",
  pregunta: "Esperando a que confirmes.",
  cuenta: "A punto de hacerlo. Di «no» para pararlo.",
};
let vozAntes = "";
let cambiandoClave = false;

function recibirVoz(v) {
  $("voz-estado").textContent = COMO_VA[v.que] ?? "";
  if (v.nivel !== undefined && vozAntes === v.que) return; // solo ha cambiado lo fuerte que suenas
  vozAntes = v.que;
  $("voz-si").setAttribute("aria-checked", v.gustos.si);
  $("voz-si").disabled = !v.clave;
  $("voz-alto").setAttribute("aria-checked", v.gustos.alto);
  for (const b of document.querySelectorAll("[data-voz]")) b.setAttribute("aria-checked", b.dataset.voz === v.gustos.voz);
  ponerClave(v.clave);
  const quedan = (oye) => Object.entries(v.cupo).filter(([m]) => m.includes("whisper") === oye).map(([, n]) => n);
  const oir = quedan(true), pensar = quedan(false);
  $("voz-quedan").textContent = oir.length && pensar.length ? `A Groq le quedan ${oir.at(-1)} consultas para oírte y ${pensar.at(-1)} para contestar. Cada orden gasta una de cada.` : "";
  $("voz-ultimas").replaceChildren(...v.ultimas.toReversed().map(paso));
}

/** Una orden, paso a paso: lo que oyó, lo que hizo y lo que contestó. */
function paso({ oido, hecho, respuesta, ms }) {
  const li = document.createElement("li");
  const linea = (nombre, texto, tarda) => {
    const p = document.createElement("p");
    const b = document.createElement("b");
    b.textContent = nombre;
    p.append(b, texto);
    if (tarda !== undefined) p.append(Object.assign(document.createElement("small"), { textContent: `${tarda} ms` }));
    li.append(p);
  };
  linea("Oí", oido || "nada", ms[0]);
  if (hecho.length) linea("Hice", hecho.join(", "));
  linea("Contesté", respuesta, ms[1]);
  return li;
}

function ponerClave(hay) {
  document.querySelector("#voz-clave").hidden = hay && !cambiandoClave;
  document.querySelector("#voz-con-clave").hidden = !hay || cambiandoClave;
}

$("voz-clave").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const caja = $("voz-caja");
  if (!caja.value.trim()) return caja.focus();
  $("voz-clave-texto").textContent = "Probándola…";
  mandar({ clave: caja.value });
  caja.value = ""; // no se queda a la vista ni en la página
});
/** Batuta contesta si la clave vale: vacío es que sí. */
function recibirClave(mal) {
  $("voz-clave-texto").textContent = mal;
  if (!mal) cambiandoClave = false;
}
$("voz-cambiar").onclick = () => { cambiandoClave = true; ponerClave(true); $("voz-caja").focus(); };
$("voz-quitar").onclick = () => mandar({ clave: "" });
$("voz-si").onclick = () => mandar({ gustos_voz: { si: $("voz-si").getAttribute("aria-checked") !== "true" } });
$("voz-alto").onclick = () => mandar({ gustos_voz: { alto: $("voz-alto").getAttribute("aria-checked") !== "true" } });

// Al elegir una voz, se oye
let prueba = null;
for (const b of document.querySelectorAll("[data-voz]")) b.onclick = () => {
  mandar({ gustos_voz: { voz: b.dataset.voz }, probar: b.dataset.voz });
};
function recibirAudio(mp3) {
  prueba?.pause();
  prueba = new Audio(`data:audio/mpeg;base64,${mp3}`);
  prueba.play().catch(() => {});
}
