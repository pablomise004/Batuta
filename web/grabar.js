"use strict";

// Va diciendo qué hacer con la mano y, mientras, Batuta guarda los recortes con esa etiqueta.
// Lo difícil es distinguir «se tocan» de «casi se tocan», así que es lo que más se graba.

const $ = (id) => document.getElementById(id);
const PREPARARSE = 3000;
const GIRA = "Sin soltar, gira la mano y muévela despacio.";
const GIRA_CASI = "Que no lleguen a tocarse. Gira la mano y muévela despacio.";

const PASOS = [
  { etiqueta: "indice-junto", corto: "Pulgar e índice juntos", titulo: "Junta pulgar e índice", texto: GIRA, dura: 9, dibujo: { pinza: "indice", quieta: true } },
  { etiqueta: "indice-casi", corto: "Casi juntos", titulo: "Casi juntos: medio dedo de hueco", texto: GIRA_CASI, dura: 9, dibujo: { pinza: "indice", quieta: true, hueco: 10 } },
  { etiqueta: "indice-separado", corto: "Separados", titulo: "Sepáralos dos o tres dedos", texto: "Gira la mano y muévela despacio.", dura: 6, dibujo: { pinza: "indice", quieta: true, hueco: 24 } },
  { etiqueta: "apuntar", corto: "Apuntar", titulo: "Apunta, como al mover el cursor", texto: "El pulgar, donde te salga solo. Muévete por toda la imagen.", dura: 8, dibujo: { fuera: ["indice"], color: ["indice"], flechas: "lados" } },
  { etiqueta: "corazon-junto", corto: "Pulgar y corazón juntos", titulo: "Junta pulgar y corazón", texto: GIRA, dura: 9, dibujo: { pinza: "corazon", quieta: true, fuera: ["indice", "anular", "menique"] } },
  { etiqueta: "corazon-casi", corto: "Casi juntos", titulo: "Casi juntos: medio dedo de hueco", texto: GIRA_CASI, dura: 9, dibujo: { pinza: "corazon", quieta: true, hueco: 10, fuera: ["indice", "anular", "menique"] } },
  { etiqueta: "scroll", corto: "Scroll", titulo: "Índice y corazón estirados", texto: "Súbelos y bájalos, como al hacer scroll.", dura: 6, dibujo: { fuera: ["indice", "corazon"], color: ["indice", "corazon"], flechas: "alto" } },
  { etiqueta: "palma", corto: "Mano abierta", titulo: "Abre la mano", texto: "Gírala y muévela despacio.", dura: 5, dibujo: { fuera: ["pulgar", "indice", "corazon", "anular", "menique"] } },
  { etiqueta: "puno", corto: "Puño", titulo: "Cierra el puño", texto: "Gíralo y muévelo despacio.", dura: 5, dibujo: { fuera: [] } },
  { etiqueta: "clic", corto: "Clics al ritmo", titulo: "Clics al ritmo del sonido", texto: "Junta con el agudo y separa con el grave.", dura: 10, ritmo: 800, dibujo: { pinza: "indice" } },
  { etiqueta: "derecho", corto: "Clics derechos al ritmo", titulo: "Ahora con el corazón y la mano abierta", texto: "Junta pulgar y corazón con el agudo y separa con el grave.", dura: 14, ritmo: 800, dibujo: { pinza: "corazon" } },
];
const TOTAL = PASOS.reduce((s, p) => s + p.dura, 0);

const HUESOS = [["pulgar", 0, 1, 2, 3, 4], ["indice", 5, 6, 7, 8], ["corazon", 9, 10, 11, 12], ["anular", 13, 14, 15, 16], ["menique", 17, 18, 19, 20]];
const COLORES = Object.fromEntries(HUESOS.map(([d]) => [d, getComputedStyle(document.documentElement).getPropertyValue("--" + d).trim()]));

const filas = PASOS.map((p) => {
  const li = document.createElement("li");
  li.innerHTML = `${p.corto}<span>${p.dura} s</span>`;
  $("pasos").append(li);
  return li;
});

// ── Conexión ──

let caida = false, canal, foto = null, ultimo = { camara: "apagada" };
const mandar = (orden) => canal.readyState === WebSocket.OPEN && canal.send(JSON.stringify(orden));

function conectar() {
  canal = new WebSocket(`ws://${location.host}/canal`);
  canal.binaryType = "arraybuffer";
  canal.onmessage = (e) => recibir(e.data);
  // Si Batuta se ha cerrado y abierto, puede ser otra versión: esta página sería la antigua
  canal.onopen = () => caida && location.reload();
  canal.onclose = () => { caida = true; parar(); mostrar({ camara: "desconectada" }); setTimeout(conectar, 1000); };
}

async function recibir(datos) {
  const largo = new DataView(datos).getUint32(0, true);
  const e = JSON.parse(new TextDecoder().decode(new Uint8Array(datos, 4, largo)));
  if (datos.byteLength > 4 + largo) {
    const nueva = await createImageBitmap(new Blob([new Uint8Array(datos, 4 + largo)], { type: "image/jpeg" }));
    foto?.close();
    foto = nueva;
  }
  mostrar(e);
}

const ESTADOS = {
  apagada: "La cámara está apagada", abriendo: "Encendiendo la cámara…", desconectada: "Batuta no está en marcha",
  encendida: "El ratón no se mueve mientras grabas.",
};

function mostrar(e) {
  if (e.camara !== "encendida" && ultimo.camara === "encendida") parar();
  ultimo = e;
  document.body.dataset.camara = e.camara;
  $("estado").textContent = ESTADOS[e.camara] ?? e.error ?? "La cámara no funciona";
  $("encender").disabled = e.camara === "abriendo" || e.camara === "desconectada";
  $("empezar").disabled = e.camara !== "encendida";
  const g = e.grabacion;
  if (g) $("guardado").textContent = g.sesiones ? `${g.sesiones} ${g.sesiones === 1 ? "grabación guardada" : "grabaciones guardadas"}, ${g.megas} MB.` : "Aún no has grabado nada.";
  $("borrar").disabled = e.camara !== "encendida" || !g?.sesiones || !!paso;
  if (e.camara === "encendida") dibujar(e);
}

function dibujar(e) {
  const lienzo = $("lienzo"), c = lienzo.getContext("2d");
  const [ancho, alto] = e.tam;
  if (lienzo.width !== ancho) [lienzo.width, lienzo.height] = [ancho, alto];
  if (foto) c.drawImage(foto, 0, 0, ancho, alto);
  c.lineCap = c.lineJoin = "round";
  c.lineWidth = 5;
  for (const m of e.manos) {
    for (const [dedo, ...puntos] of HUESOS) {
      c.strokeStyle = COLORES[dedo];
      c.globalAlpha = m.principal ? 0.9 : 0.35;
      c.beginPath();
      puntos.forEach((i, n) => c[n ? "lineTo" : "moveTo"](m.puntos[i][0] * ancho, m.puntos[i][1] * alto));
      c.stroke();
    }
  }
  c.globalAlpha = 1;
}

// ── Guion ──

let paso = null; // { i, fase: "prepara" | "graba", lleva, antes, junta }
let audio = null;

function pitar(tono, dura = 0.09) {
  audio ??= new AudioContext();
  const o = audio.createOscillator(), v = audio.createGain();
  o.frequency.value = tono;
  v.gain.setValueAtTime(0.12, audio.currentTime);
  v.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + dura);
  o.connect(v).connect(audio.destination);
  o.start();
  o.stop(audio.currentTime + dura);
}

function entrar(i) {
  if (i === PASOS.length) return acabar();
  const p = PASOS[i];
  paso = { i, fase: "prepara", lleva: 0, antes: performance.now(), junta: null };
  mandar({ etiqueta: null });
  $("orden").hidden = false;
  $("orden").classList.add("prepara");
  $("orden-dibujo").replaceChildren(dibujarGesto(p.dibujo));
  $("orden-titulo").textContent = p.titulo;
  $("orden-texto").textContent = p.texto;
  filas.forEach((f, n) => { f.classList.toggle("ahora", n === i); f.classList.toggle("hecho", n < i); });
  filas[i].scrollIntoView({ block: "nearest" });
}

function avanzar() {
  if (!paso) return;
  const ahora = performance.now(), p = PASOS[paso.i];
  const dt = Math.min(ahora - paso.antes, 1000);
  paso.antes = ahora;
  const veo = ultimo.manos?.length > 0;
  if (paso.fase === "prepara" || veo) paso.lleva += dt; // sin mano a la vista, el tiempo espera
  const total = paso.fase === "prepara" ? PREPARARSE : p.dura * 1000;
  $("avance").style.transform = `scaleX(${Math.min(paso.lleva / total, 1)})`;
  $("cuenta").textContent = Math.ceil((total - paso.lleva) / 1000) || "";
  if (paso.fase === "graba") {
    $("orden-texto").textContent = veo ? p.texto : "No veo tu mano: vuelve a ponerla delante.";
    const junta = p.ritmo && Math.floor(paso.lleva / p.ritmo) % 2 === 0;
    if (p.ritmo && junta !== paso.junta) {
      paso.junta = junta;
      pitar(junta ? 880 : 440);
      $("orden-titulo").textContent = junta ? "Junta" : "Separa";
      mandar({ etiqueta: p.etiqueta + (junta ? "-junto" : "-suelto") });
    }
  }
  if (paso.lleva < total) return requestAnimationFrame(avanzar);
  if (paso.fase === "graba") entrar(paso.i + 1);
  else {
    Object.assign(paso, { fase: "graba", lleva: 0 });
    $("orden").classList.remove("prepara");
    if (!p.ritmo) { pitar(660); mandar({ etiqueta: p.etiqueta }); }
  }
  requestAnimationFrame(avanzar);
}

function parar() {
  if (!paso) return;
  paso = null;
  mandar({ grabar: "terminar" });
  $("orden").hidden = true;
  $("empezar").textContent = "Empezar";
  $("empezar").classList.remove("suave");
  filas.forEach((f) => f.classList.remove("ahora"));
}

function acabar() {
  parar();
  filas.forEach((f) => f.classList.add("hecho"));
  pitar(660); setTimeout(() => pitar(990, 0.2), 130);
  $("empezar").textContent = "Grabar otra vez";
  $("resumen").textContent = "Guardado. Una segunda vez con menos luz o algo más lejos ayuda mucho.";
}

$("empezar").onclick = () => {
  if (paso) return parar();
  mandar({ grabar: "empezar" });
  $("empezar").textContent = "Parar";
  $("empezar").classList.add("suave");
  filas.forEach((f) => f.classList.remove("hecho"));
  entrar(0);
  requestAnimationFrame(avanzar);
};
$("encender").onclick = () => mandar({ camara: true });

// Borrar pide un segundo clic
let seguro = 0;
$("borrar").onclick = () => {
  clearTimeout(seguro);
  if (seguro) { seguro = 0; mandar({ grabar: "borrar" }); $("borrar").textContent = "Borrar lo grabado"; return; }
  $("borrar").textContent = "¿Borrarlo todo?";
  seguro = setTimeout(() => { seguro = 0; $("borrar").textContent = "Borrar lo grabado"; }, 3000);
};

$("resumen").textContent = `Son unos ${Math.round((TOTAL + PASOS.length * 3) / 60)} minutos. Ponte como cuando usas Batuta, y mira la pantalla o escucha el sonido.`;
conectar();
// Sin la página delante no se puede seguir el guion, y lo grabado llevaría el nombre que no es
document.addEventListener("visibilitychange", () => document.hidden && parar());
