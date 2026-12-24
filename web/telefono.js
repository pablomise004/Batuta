"use strict";

// El móvil, en «Por dentro»: tu servidor, el código para emparejar y los móviles que pueden mandar.
// Usa $ y mandar de visor.js, que le pasa lo que llega.

const COMO_VA_MOVIL = {
  sin_servidor: "El móvil y el ordenador se encuentran en tu servidor. Pon su dirección para empezar.",
  conectando: "Buscando tu servidor…",
  dentro: "Listo. El móvil y este ordenador ya pueden hablarse desde cualquier sitio.",
};
let movilAhora = null;
let relojQr = 0;

function recibirMovil(m) {
  movilAhora = m;
  const dentro = m.que === "dentro";
  $("movil-estado").textContent = m.que === "fallo" ? `${m.motivo} Lo vuelvo a intentar yo solo.` : COMO_VA_MOVIL[m.que];
  $("movil-servidor").hidden = !!m.servidor;
  $("movil-con-servidor").hidden = !m.servidor;
  $("movil-lista").replaceChildren(...m.moviles.map(fichaMovil));
  const con = m.moviles.find((c) => c.conectado);
  $("puente").dataset.que = m.que;
  $("puente").classList.toggle("unido", dentro && !!con);
  $("movil-titulo").textContent = con ? "Tu móvil está conectado" : "Batuta en el móvil";
  $("movil-nombre").textContent = con?.nombre ?? "Tu móvil";
  $("movil-sitio").textContent = m.servidor ?? "Tu servidor";
  $("movil-nuevo").disabled = !dentro;
  $("movil-nuevo").textContent = m.moviles.length ? "Añadir otro móvil" : "Añadir un móvil";
  $("movil-nuevo").hidden = !!m.qr || !m.servidor;
  ponerQr(m.qr);
}

function fichaMovil({ id, nombre, desde, conectado }) {
  const li = document.createElement("li");
  li.className = conectado ? "si" : "";
  const texto = document.createElement("p");
  const b = document.createElement("b");
  b.textContent = nombre;
  const fecha = new Date(desde * 1000).toLocaleDateString("es-ES", { day: "numeric", month: "long" });
  texto.append(b, Object.assign(document.createElement("small"), { textContent: conectado ? "Conectado ahora" : `Emparejado el ${fecha}` }));
  const quitar = Object.assign(document.createElement("button"), { className: "boton suave", textContent: "Desvincular" });
  let seguro = 0;
  quitar.onclick = () => {
    if (seguro && performance.now() - seguro > 450) return mandar({ movil: "desvincular", id });
    if (seguro) return; // un doble clic no vale
    seguro = performance.now();
    quitar.textContent = "¿Seguro?";
    setTimeout(() => { seguro = 0; quitar.textContent = "Desvincular"; }, 3000);
  };
  li.append(Object.assign(document.createElement("i"), { ariaHidden: "true" }), texto, quitar);
  return li;
}

/** El código, con lo que le queda. Lo dibuja Batuta: aquí solo se enseña. */
function ponerQr(qr) {
  clearInterval(relojQr);
  $("movil-qr").hidden = !qr;
  if (!qr) return $("movil-dibujo").replaceChildren();
  const svg = new DOMParser().parseFromString(qr.dibujo, "text/html").querySelector("svg");
  svg.setAttribute("aria-label", "Código para emparejar el móvil");
  $("movil-dibujo").replaceChildren(svg);
  const hasta = performance.now() + qr.quedan * 1000;
  const contar = () => {
    const s = Math.max(0, Math.round((hasta - performance.now()) / 1000));
    $("movil-quedan").textContent = `Vale ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} y para un solo móvil.`;
  };
  contar();
  relojQr = setInterval(contar, 1000);
}

$("movil-servidor").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const sitio = $("movil-direccion"), alta = $("movil-alta");
  const falta = !sitio.value.trim() ? sitio : !alta.value.trim() ? alta : null;
  if (falta) return falta.focus();
  $("movil-mal").textContent = "Probando…";
  mandar({ movil: "servidor", direccion: sitio.value, alta: alta.value });
});
/** Batuta contesta qué tal ha ido: vacío es que bien. */
function recibirServidor(mal) {
  $("movil-mal").textContent = mal;
  if (!mal) $("movil-alta").value = "";
}
$("movil-nuevo").onclick = () => mandar({ movil: "emparejar" });
$("movil-dejarlo").onclick = () => mandar({ movil: "no_emparejar" });
$("movil-copiar").onclick = async () => {
  await navigator.clipboard.writeText(movilAhora?.qr?.enlace ?? "");
  $("movil-copiar").textContent = "Copiado";
  setTimeout(() => ($("movil-copiar").textContent = "Copiar el código"), 1500);
};
let olvidar = 0;
$("movil-otro").onclick = () => {
  if (olvidar && performance.now() - olvidar > 450) return (olvidar = 0), ($("movil-otro").textContent = "Dejar de usar este servidor"), mandar({ movil: "quitar_servidor" });
  if (olvidar) return;
  olvidar = performance.now();
  $("movil-otro").textContent = "¿Seguro? Se desvinculan todos";
  setTimeout(() => { olvidar = 0; $("movil-otro").textContent = "Dejar de usar este servidor"; }, 3500);
};
