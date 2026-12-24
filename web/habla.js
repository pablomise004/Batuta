"use strict";

// La voz, en «Por dentro»: las claves de Groq, cómo contesta y qué ha pasado con las últimas órdenes.
// Usa $ y mandar de visor.js, que le pasa lo que llega.

const COMO_VA = {
  apagada: "El micrófono está cerrado",
  sin_clave: "Falta una clave de Groq",
  sin_micro: "No me llega sonido",
  sin_idioma: "Falta el español",
  espera: "Di «Oye Windows»",
  oyendo: "Te escucho…",
  pensando: "Pensando…",
  hablando: "Contestando…",
  pregunta: "¿Lo hago?",
  cuenta: "Di «no» para pararlo",
};
const QUE_HACER = {
  sin_clave: "Es gratis: se saca en la página de Groq y se pega aquí debajo.",
  sin_micro: "Mira si hay un micrófono conectado, y si Windows deja usarlo en Privacidad, Micrófono.",
  sin_idioma: "A este Windows le falta el reconocimiento de voz en español. Se añade en Configuración, Hora e idioma, Voz.",
};
const LO_QUE_SALE = document.querySelector("#voz-cabeza .entradilla").textContent;
let vozAntes = "";
let cambiandoClave = false;

function recibirVoz(v) {
  escucharVoz(v);
  $("voz-estado").textContent = v.que === "oyendo" && v.sigue ? "Te sigo escuchando…" : COMO_VA[v.que] ?? "";
  $("voz-cabeza").querySelector(".entradilla").textContent = QUE_HACER[v.que] ?? LO_QUE_SALE;
  if (v.nivel !== undefined && vozAntes === v.que) return; // solo ha cambiado lo fuerte que suenas
  vozAntes = v.que;
  $("voz-si").setAttribute("aria-checked", v.gustos.si);
  $("voz-si").disabled = !v.clave;
  $("voz-alto").setAttribute("aria-checked", v.gustos.alto);
  for (const b of document.querySelectorAll("[data-voz]")) b.setAttribute("aria-checked", b.dataset.voz === v.gustos.voz);
  ponerClave(v.clave, v.cuantas ?? (v.clave ? 1 : 0));
  ponerMisClaves(v.finales ?? [], v.gasto ?? []);
  $("voz-cupo").replaceChildren(...v.cupo.map(consultas));
  $("voz-quedan").hidden = !v.cupo.some((c) => c.espera) && (v.cuantas ?? 1) < 2 || !v.cupo.length;
  $("voz-ultimas").replaceChildren(...v.ultimas.toReversed().map(paso));
  $("voz-oidos-caja").hidden = !v.oidos?.length;
  $("voz-charla-caja").hidden = !v.charla?.length;
  $("voz-charla").replaceChildren(...(v.charla ?? []).flatMap(({ tu, yo }) => [
    Object.assign(document.createElement("li"), { className: "tu", textContent: tu }),
    Object.assign(document.createElement("li"), { className: "yo", textContent: yo }),
  ]));
  $("voz-oidos").replaceChildren(...(v.oidos ?? []).toReversed().map(llamada));
}

const rato = (s) => (s >= 5400 ? `${Math.round(s / 3600)} h` : s >= 60 ? `${Math.round(s / 60)} min` : `${s} s`);

/** Las consultas que le quedan a un modelo de Groq, como una barra que se vacía. */
function consultas({ para, quedan, de, llenas_en, espera }) {
  const li = document.createElement("li");
  li.className = quedan && !espera ? "fila si" : "fila";
  const nombre = Object.assign(document.createElement("span"), { textContent: para === "oír" ? "Oírte" : "Contestar" });
  const pista = Object.assign(document.createElement("div"), { className: "pista" });
  const relleno = Object.assign(document.createElement("div"), { className: "relleno" });
  relleno.style.transform = `scaleX(${de ? quedan / de : 0})`;
  pista.append(relleno);
  const cuando = espera ? `, vuelve en ${rato(espera)}` : llenas_en ? `, todas en ${rato(llenas_en)}` : "";
  li.append(nombre, pista, Object.assign(document.createElement("span"), { className: "valor", textContent: `${quedan} de ${de}${cuando}` }));
  return li;
}

/** Una vez que Windows creyó oír «Oye Windows»: a qué hora y lo seguro que estaba. */
function llamada({ hora, seguro, vale }) {
  const fila = document.createElement("li");
  fila.className = "fila" + (vale ? " si" : "");
  const nombre = Object.assign(document.createElement("span"), { textContent: hora });
  const pista = Object.assign(document.createElement("span"), { className: "pista" });
  const relleno = Object.assign(document.createElement("span"), { className: "relleno" });
  relleno.style.cssText = `display:block;--color:${vale ? "var(--indice)" : "var(--texto2)"};transform:scaleX(${seguro})`;
  pista.append(relleno);
  const valor = Object.assign(document.createElement("span"), { className: "valor", textContent: `${Math.round(seguro * 100)} %` });
  fila.append(nombre, pista, valor);
  return fila;
}

/** Una orden, paso a paso: lo que oyó, lo que hizo y lo que contestó. */
function paso({ oido, hecho, respuesta, ms, movil }) {
  const li = document.createElement("li");
  const linea = (nombre, texto, tarda) => {
    const p = document.createElement("p");
    const b = document.createElement("b");
    b.textContent = nombre;
    p.append(b, texto);
    if (tarda !== undefined) p.append(Object.assign(document.createElement("small"), { textContent: `${tarda} ms` }));
    li.append(p);
  };
  linea(movil ? "Móvil" : "Oí", oido || "nada", ms[0]);
  if (hecho.length) linea("Hice", hecho.join(", "));
  linea("Contesté", respuesta, ms[1]);
  return li;
}

function ponerClave(hay, cuantas = 0) {
  $("voz-clave").hidden = hay && !cambiandoClave;
  $("voz-con-clave").hidden = $("voz-quitar").hidden = !hay;
  $("voz-anadir").hidden = !hay || cambiandoClave;
  const texto = $("voz-cuantas");
  if (texto) {
    texto.hidden = cuantas < 1;
    texto.textContent =
      cuantas > 1
        ? `Tienes ${cuantas} cuentas de Groq. Si una se agota, pasa sola a la siguiente.`
        : cuantas === 1
          ? "Tienes 1 cuenta de Groq. Puedes añadir más."
          : "";
  }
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

$("voz-anadir").onclick = () => {
  cambiandoClave = true;
  ponerClave(true, document.querySelectorAll("#claves-groq li").length);
  $("voz-caja").focus();
};
$("voz-quitar").onclick = () => mandar({ clave: "" });
$("voz-si").onclick = () => mandar({ gustos_voz: { si: $("voz-si").getAttribute("aria-checked") !== "true" } });
$("voz-alto").onclick = () => mandar({ gustos_voz: { alto: $("voz-alto").getAttribute("aria-checked") !== "true" } });

// Al elegir una voz, se oye
let prueba = null;
for (const b of document.querySelectorAll("[data-voz]"))
  b.onclick = () => {
    mandar({ gustos_voz: { voz: b.dataset.voz }, probar: b.dataset.voz });
  };

function recibirAudio(mp3) {
  prueba?.pause();
  prueba = new Audio(`data:audio/mpeg;base64,${mp3}`);
  prueba.play().catch(() => {});
}

// «Mis claves»: tapadas salvo el final; la entera solo llega si la pides.
let finalesAntes = "";
function ponerMisClaves(finales, gasto) {
  for (const [i, g] of gasto.entries()) ponerGasto(i, g);
  if (finales.join() === finalesAntes) return;
  finalesAntes = finales.join();
  $("claves-ninguna").hidden = finales.length > 0;
  $("claves-groq").replaceChildren(...finales.map((fin, i) => {
    const li = document.createElement("li");
    const texto = document.createElement("code");
    texto.id = `clave-${i}`;
    texto.textContent = `gsk_••••••••${fin}`;
    const boton = (nombre, accion) => {
      const b = document.createElement("button");
      b.className = "boton suave";
      b.textContent = nombre;
      b.onclick = () => accion(b);
      return b;
    };
    const ver = boton("Ver", (b) => {
      if (texto.dataset.vista) {
        delete texto.dataset.vista;
        texto.textContent = `gsk_••••••••${fin}`;
        b.textContent = "Ver";
      } else mandar({ ver_clave: i });
    });
    const copiar = boton("Copiar", async (b) => {
      pedirParaCopiar = i;
      mandar({ ver_clave: i });
    });
    let seguro = false;
    const quitar = boton("Quitar", (b) => {
      if (!seguro) { seguro = true; b.textContent = "¿Seguro?"; setTimeout(() => { seguro = false; b.textContent = "Quitar"; }, 3000); return; }
      mandar({ quitar_clave: i });
    });
    const arriba = document.createElement("div");
    arriba.className = "arriba";
    arriba.append(texto, ver, copiar, quitar);
    const abajo = document.createElement("div");
    abajo.className = "gasto";
    abajo.id = `gasto-${i}`;
    li.append(arriba, abajo);
    return li;
  }));
  for (const [i, g] of gasto.entries()) ponerGasto(i, g);
}

const horas = (s) => (s >= 3600 ? `${Math.round(s / 3600)} h` : `${Math.max(1, Math.round(s / 60))} min`);
function ponerGasto(i, g) {
  const sitio = $(`gasto-${i}`);
  if (!sitio) return;
  if (!g.length) {
    sitio.textContent = "Aún sin usar: Groq dirá cuántas quedan la primera vez.";
    return;
  }
  sitio.replaceChildren(...g.map((d) => {
    const fila = document.createElement("div");
    fila.className = "uso";
    const nombre = document.createElement("span");
    nombre.textContent = d.para === "oír" ? "Oírte" : "Contestar";
    const pista = document.createElement("span");
    pista.className = "pista";
    const relleno = document.createElement("span");
    relleno.className = "relleno";
    relleno.style.transform = `scaleX(${d.de ? d.quedan / d.de : 0})`;
    pista.append(relleno);
    const cuanto = document.createElement("span");
    cuanto.className = "cuanto";
    cuanto.textContent = `${d.quedan} de ${d.de}` + (d.quedan < d.de && d.llenas_en ? ` · llena en ${horas(d.llenas_en)}` : "");
    fila.append(nombre, pista, cuanto);
    return fila;
  }));
}
let pedirParaCopiar = null;
function recibirClaveVista({ i, texto }) {
  if (!texto) return;
  if (pedirParaCopiar === i) {
    pedirParaCopiar = null;
    navigator.clipboard.writeText(texto);
    return;
  }
  const sitio = $(`clave-${i}`);
  if (!sitio) return;
  sitio.textContent = texto;
  sitio.dataset.vista = "1";
  sitio.nextSibling.textContent = "Ocultar";
}

$("voz-olvidar").onclick = () => mandar({ voz: "olvidar" });
