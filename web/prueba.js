"use strict";

// La prueba guiada: pide un gesto cada vez, mira lo que Batuta entiende y apunta lo que sobra, lo que falta y lo que confunde.
// El cursor es el de verdad; los clics, el scroll y el volumen llegan por el canal y no tocan nada de Windows.

const $ = (id) => document.getElementById(id);
const PAUSA = 900; // entre un paso y otro
const DOS_CLICS = 600; // dos clics más juntos que esto son un doble clic
const SIN_MANO = 400; // menos que esto es un parpadeo, no una mano perdida
const LINEA = 100; // píxeles por línea de scroll, como en un navegador
const FILA = 100;

const g = (id) => LEYENDA.find((l) => l.id === id);
const ABIERTA = { fuera: ["pulgar", "indice", "corazon", "anular", "menique"] };
const llegar = (x, y, lado) => ({ que: "llegar", titulo: "Llega al recuadro", texto: "Quédate dentro un momento. Sin hacer clic.", x, y, lado, dibujo: g("mover"), limite: 14 });
const clic = (que, titulo, x, y) => ({ que, titulo, texto: "Dentro del recuadro.", x, y, lado: 110, dibujo: g(que === "izquierdo" ? "clic" : que), limite: 14 });
const scroll = (lineas, titulo, texto) => ({ que: "scroll", lineas, titulo, texto, dibujo: g("scroll"), limite: 25 });
const volumen = (a) => ({ que: "volumen", a, titulo: `Volumen al ${a} %`, texto: "Pon la mano en garra y gírala. Al llegar, ábrela.", dibujo: g("volumen"), limite: 25 });
const arrastrar = (x, y, hx, hy) => ({ que: "arrastre", titulo: "Arrastra la ficha a su hueco", texto: "Junta pulgar e índice, espera al aviso y muévela.", x, y, hx, hy, lado: 110, dibujo: g("arrastrar"), limite: 22 });
const PANTALLAS = { que: "pantallas", titulo: "Ve a la otra pantalla", texto: "Lleva allí el cursor, quédate un momento y vuelve a esta.", dibujo: g("mover"), limite: 25 };

const PASOS = [
  llegar(0.14, 0.24, 150), llegar(0.87, 0.76, 150), llegar(0.86, 0.2, 110), llegar(0.12, 0.8, 110), llegar(0.5, 0.88, 80), llegar(0.93, 0.5, 80),
  clic("izquierdo", "Haz clic aquí", 0.16, 0.5), clic("izquierdo", "Clic aquí", 0.84, 0.3), clic("izquierdo", "Clic aquí", 0.2, 0.82),
  clic("doble", "Doble clic", 0.84, 0.7), clic("izquierdo", "Un clic, solo uno", 0.5, 0.86), clic("doble", "Doble clic", 0.14, 0.26),
  clic("derecho", "Clic derecho", 0.85, 0.5), clic("derecho", "Clic derecho", 0.18, 0.7), clic("rueda", "Clic de rueda", 0.82, 0.8), clic("rueda", "Clic de rueda", 0.16, 0.34),
  { que: "pasear", titulo: "Pasea el cursor por toda la pantalla", texto: "Señala cosas, de lado a lado y de arriba abajo. Sin hacer clic.", dibujo: g("mover"), dura: 10 },
  arrastrar(0.16, 0.8, 0.8, 0.82), arrastrar(0.86, 0.24, 0.16, 0.22),
  { que: "quieto", titulo: "Aguanta dentro", texto: "Apunta al recuadro y no te muevas.", x: 0.5, y: 0.86, lado: 90, dibujo: g("mover"), dura: 5, limite: 18 },
  scroll(-30, "Baja hasta la ficha amarilla", "Dos dedos juntos hacia abajo. Párate cuando esté en el marco."), scroll(30, "Ahora sube hasta la ficha", "Dos dedos hacia arriba. Párate en el marco."),
  scroll(-6, "Baja solo un poco", "La ficha está cerca: con cuidado."), scroll(6, "Sube solo un poco", "Con cuidado."),
  volumen(25), volumen(80), volumen(50),
  { que: "hablar", titulo: "Abre la mano y muévela como si hablaras", texto: "Gesticula tranquilo, sin querer hacer nada.", dibujo: ABIERTA, dura: 8 },
  { que: "salir", titulo: "Baja la mano a la mesa y vuelve", texto: "Quítala de la cámara y ponte otra vez a apuntar.", dibujo: g("mover"), limite: 15 },
  PANTALLAS, llegar(0.2, 0.5, 80), PANTALLAS, llegar(0.8, 0.5, 80),
];
const GESTOS = { llegar: "Llegar a un sitio", izquierdo: "Clic", doble: "Doble clic", derecho: "Clic derecho", rueda: "Clic de rueda", pasear: "Mover sin hacer nada", arrastre: "Arrastrar", quieto: "Aguantar quieto",
  scroll: "Scroll", volumen: "Volumen", hablar: "Mano suelta", salir: "Quitar la mano y volver", pantallas: "Cambiar de pantalla" };
const DE_CLIC = ["izquierdo", "doble", "derecho", "rueda"];

let canal, caida = false, ultimo = { camara: "apagada" };
let prueba = null; // la que está en marcha
let raton = { x: 0, y: 0, t: -1e9 };
const mandar = (orden) => canal.readyState === WebSocket.OPEN && canal.send(JSON.stringify(orden));

function conectar() {
  canal = new WebSocket(`ws://${location.host}/canal`);
  canal.binaryType = "arraybuffer";
  canal.onmessage = (e) => {
    if (typeof e.data === "string") return;
    recibir(JSON.parse(new TextDecoder().decode(new Uint8Array(e.data, 4, new DataView(e.data).getUint32(0, true)))));
  };
  canal.onopen = () => caida && location.reload();
  canal.onclose = () => { caida = true; dejarlo(); recibir({ camara: "desconectada" }); setTimeout(conectar, 1000); };
}

const ESTADOS = { apagada: "La cámara se enciende al empezar.", abriendo: "Encendiendo la cámara…", desconectada: "Batuta no está en marcha.", encendida: "La cámara está lista." };

function recibir(e) {
  ultimo = e;
  $("estado").textContent = ESTADOS[e.camara] ?? e.error ?? "La cámara no funciona.";
  $("empezar").disabled = e.camara === "abriendo" || e.camara === "desconectada";
  if (esperando && e.camara === "encendida") empezar();
  if (prueba) mirar(e);
}

// ── Empezar y acabar ──

let esperando = false; // a que se encienda la cámara

function pedir() {
  document.documentElement.requestFullscreen?.().catch(() => {}); // sin pantalla completa también se puede
  if (ultimo.camara === "encendida") return empezar();
  esperando = true;
  mandar({ camara: true });
}

function empezar() {
  esperando = false;
  const varias = ultimo.pantallas?.length > 1;
  prueba = {
    pasos: PASOS.filter((p) => varias || p.que !== "pantallas"), i: -1, fase: "pausa", hasta: performance.now() + 1500, antes: performance.now(), empezo: performance.now(),
    ultimo: null, girado: null, mia: null, mano: true, sinMano: 0, caja: null, otra: false, scroll: null, volumen: null, clic: null, hecho: null,
    d: { pasos: [], falsos: [], confundidos: [], muestras: [], perdidas: { abajo: 0, arriba: 0, izquierda: 0, derecha: 0, medio: 0 }, luz: [], fps: [], cara: [], saltos: 0, pasadas: 0,
      ajustes: { firmeza: ultimo.ajustes.firmeza, scroll: ultimo.ajustes.scroll } },
  };
  document.body.dataset.fase = "prueba";
  mandar({ grabar: "empezar", prueba: true });
  escribir({ titulo: "Pon la mano como siempre", texto: "Apunta con el índice. Empezamos.", dibujo: g("mover") });
  ["recuadro", "pieza", "tira", "medidor"].forEach((id) => ($(id).hidden = true));
  $("contador").textContent = "";
  $("cuenta").textContent = "";
  requestAnimationFrame(avanzar);
}

function dejarlo() {
  if (!prueba) return;
  prueba = null;
  mandar({ grabar: "terminar" });
  document.body.dataset.fase = "portada";
  if (document.fullscreenElement) document.exitFullscreen();
}

function acabar() {
  const informe = hacerInforme(prueba.d);
  const antes = ultimo.grabacion?.informes?.[0];
  mandar({ informe });
  mandar({ etiqueta: null });
  mandar({ grabar: "terminar" });
  prueba = null;
  pitar(660); setTimeout(() => pitar(990, 0.2), 130);
  document.body.dataset.fase = "final";
  if (document.fullscreenElement) document.exitFullscreen();
  ensenar(informe, antes);
}

// ── Un paso ──

function escribir(p) {
  $("dibujo").replaceChildren(dibujarGesto(p.dibujo));
  $("titulo").textContent = p.titulo;
  $("texto").textContent = p.texto;
  $("orden").classList.remove("bien", "mal", "entra");
  void $("orden").offsetWidth; // para que la entrada vuelva a empezar
  $("orden").classList.add("entra");
}

function poner(nodo, x, y, lado) {
  nodo.hidden = false;
  Object.assign(nodo.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${lado}px`, height: `${lado}px` });
}

function entrar() {
  const s = prueba;
  s.i++;
  if (s.i === s.pasos.length) return acabar();
  const p = (s.paso = { ...s.pasos[s.i] });
  Object.assign(s, { fase: "paso", lleva: 0, dentro: 0, hecho: null, clic: null });
  escribir(p);
  $("cuenta").textContent = `${s.i + 1} de ${s.pasos.length}`;
  $("avance").style.transform = `scaleX(${s.i / s.pasos.length})`;
  for (const id of ["recuadro", "pieza", "tira", "medidor"]) $(id).hidden = true;
  $("recuadro").className = "recuadro" + (p.que === "arrastre" ? " hueco" : "");
  $("recuadro").firstChild.style.transform = "";
  if (p.x && p.que !== "arrastre") poner($("recuadro"), p.x, p.y, p.lado);
  if (p.que === "arrastre") { poner($("recuadro"), p.hx, p.hy, p.lado * 1.5); poner($("pieza"), p.x, p.y, p.lado); }
  if (p.que === "scroll") {
    s.scroll = { va: 0, meta: -p.lineas * LINEA, lado: Math.sign(-p.lineas), llego: false };
    const filas = [];
    for (let i = -45; i <= 45; i++) { const f = document.createElement("div"); f.style.top = `${206 + i * FILA}px`; f.className = i * FILA === s.scroll.meta ? "meta" : ""; filas.push(f); }
    $("filas").replaceChildren(...filas);
    $("tira").hidden = false;
    moverTira();
  }
  if (p.que === "volumen") { $("medidor").hidden = false; $("marca").style.left = `${p.a}%`; pintarVolumen(); }
  mandar({ etiqueta: `prueba-${p.que}` });
  pitar(880);
}

function salir(bien) {
  const s = prueba;
  if (s.fase !== "paso") return;
  s.d.pasos.push({ que: s.paso.que, bien, segundos: Math.round(s.lleva / 100) / 10 });
  Object.assign(s, { fase: "pausa", hasta: performance.now() + PAUSA });
  $("orden").classList.add(bien ? "bien" : "mal");
  $("titulo").textContent = bien ? "Bien" : "Lo dejamos, seguimos";
  $("texto").textContent = "";
  $("recuadro").classList.toggle("dentro", bien);
  if (bien) pitar(1175, 0.06);
  mandar({ etiqueta: "prueba-entre" });
}

function avanzar() {
  const s = prueba;
  if (!s) return;
  const ahora = performance.now(), dt = Math.min(ahora - s.antes, 200);
  s.antes = ahora;
  if (s.fase === "pausa") {
    if (ahora > s.hasta && (s.mano || s.i < 0 && ahora > s.hasta + 4000)) entrar();
    return prueba && requestAnimationFrame(avanzar);
  }
  const p = s.paso;
  if (s.mano || p.que === "salir") s.lleva += dt; // sin mano a la vista, el tiempo espera
  else if (!$("texto").dataset.sin) { $("texto").dataset.sin = "1"; $("texto").textContent = "No veo tu mano: vuelve a ponerla delante."; }
  if (s.mano && $("texto").dataset.sin) { delete $("texto").dataset.sin; $("texto").textContent = p.texto; }
  const total = (p.limite ?? p.dura) * 1000;
  $("tiempo").style.transform = `scaleX(${Math.max(0, 1 - s.lleva / total)})`;

  const dentro = p.x && p.que !== "arrastre" && encima(p.x, p.y, p.lado);
  if (p.x && p.que !== "arrastre") $("recuadro").classList.toggle("dentro", dentro);
  if (p.que === "llegar") aguantar(dentro, 600, dt);
  else if (p.que === "quieto") aguantar(dentro, p.dura * 1000, dt);
  else if (p.que === "scroll") {
    const enMarco = Math.abs(s.scroll.va - s.scroll.meta) < 45;
    $("tira").classList.toggle("dentro", enMarco);
    const resto = (s.scroll.meta - s.scroll.va) * s.scroll.lado; // negativo: se ha pasado
    if (enMarco) s.scroll.llego = true;
    if (resto < -90 && !s.scroll.pasado) { s.scroll.pasado = true; s.d.pasadas++; }
    if (resto > -45) s.scroll.pasado = false;
    aguantar(enMarco, 800, dt);
  } else if (p.que === "volumen") {
    const cerca = Math.abs(s.volumen - p.a) <= 4;
    $("medidor").classList.toggle("dentro", cerca);
    aguantar(cerca && ultimo.aviso?.codigo !== "volumen", 500, dt);
  } else if (p.que === "pantallas") {
    if (s.otra) s.dentro += dt;
    if (s.dentro > 700 && !p.visto) { p.visto = true; pitar(1175, 0.06); }
    if (p.visto && !s.otra) salir(true);
  } else if (p.que === "salir") {
    if (!s.mano) p.fuera = (p.fuera ?? 0) + dt;
    if (p.fuera > 700 && s.mano) aguantar(true, 900, dt);
  } else if (p.que === "arrastre" && p.cogida) {
    p.px = raton.x + p.cogida.x;
    p.py = raton.y + p.cogida.y;
    Object.assign($("pieza").style, { left: `${p.px}px`, top: `${p.py}px` });
    $("recuadro").classList.toggle("dentro", enHueco(p));
  }
  if (s.fase === "paso" && s.lleva > total) salir(p.que === "pasear" || p.que === "hablar");
  requestAnimationFrame(avanzar);
}

function aguantar(si, cuanto, dt) {
  const s = prueba;
  s.dentro = si ? s.dentro + dt : 0;
  if (!$("recuadro").hidden) $("recuadro").firstChild.style.transform = `scaleY(${Math.min(s.dentro / cuanto, 1)})`;
  if (s.dentro >= cuanto) salir(true);
}

const encima = (x, y, lado, holgura = 0) => Math.max(Math.abs(raton.x - x * innerWidth), Math.abs(raton.y - y * innerHeight)) <= lado / 2 + holgura && !prueba.otra;
const enHueco = (p) => Math.max(Math.abs(p.px - p.hx * innerWidth), Math.abs(p.py - p.hy * innerHeight)) < p.lado * 0.45;

function moverTira() { $("filas").style.transform = `translateY(${-prueba.scroll.va}px)`; }
function pintarVolumen() {
  $("nivel").textContent = `${prueba.volumen ?? 50} %`;
  $("lleno").style.setProperty("--falta", `${100 - (prueba.volumen ?? 50)}%`);
}

// ── Lo que cuenta Batuta ──

function mirar(e) {
  if (e.camara !== "encendida" || (e.raton === false && performance.now() - prueba.empezo > 1500)) return dejarlo(); // apagada, o F8
  if (!e.prueba) return;
  const s = prueba, ahora = performance.now(), mano = e.manos.find((m) => m.principal);

  // La mano: dónde está, y por dónde se va
  if (mano) {
    const [ancho, alto] = e.tam, p = mano.puntos.map(([x, y]) => [x * ancho, y * alto]), lejos = (a, b) => Math.hypot(p[a][0] - p[b][0], p[a][1] - p[b][1]);
    const xs = mano.puntos.map((q) => q[0]), ys = mano.puntos.map((q) => q[1]), palma = lejos(0, 9);
    s.caja = { izquierda: Math.min(...xs), derecha: 1 - Math.max(...xs), arriba: Math.min(...ys), abajo: 1 - Math.max(...ys) };
    if (s.fase === "paso" && s.paso.que !== "salir") {
      const borde = Object.fromEntries(Object.entries(s.caja).map(([l, v]) => [l, v < 0.015]));
      s.d.muestras.push({ x: [0, 5, 9, 17].reduce((t, i) => t + mano.puntos[i][0] / 4, 0), y: [0, 5, 9, 17].reduce((t, i) => t + mano.puntos[i][1] / 4, 0), palma: palma / alto, ancha: lejos(5, 17) / palma, ...borde });
      s.d.luz.push(e.luz);
      s.d.fps.push(e.fps);
    }
    s.sinMano = 0;
    s.mano = true;
  } else {
    s.sinMano ||= ahora;
    if (s.mano && ahora - s.sinMano > SIN_MANO) {
      s.mano = false;
      if (s.i >= 0 && s.paso?.que !== "salir" && s.caja) {
        const [lado, hueco] = Object.entries(s.caja).sort((a, b) => a[1] - b[1])[0];
        s.d.perdidas[hueco < 0.05 ? lado : "medio"]++;
      }
    }
  }
  if (e.cara) s.d.cara.push((e.cara[0] + e.cara[2]) / 2 / e.tam[0]);

  // En qué pantalla está el cursor
  const cual = e.pantallas.findIndex(([x0, y0, x1, y1]) => e.cursor[0] >= x0 && e.cursor[0] < x1 && e.cursor[1] >= y0 && e.cursor[1] < y1);
  if (s.mia === null && ahora - raton.t < 150) s.mia = cual;
  const otra = s.mia !== null && cual >= 0 && cual !== s.mia;
  if (otra && !s.otra && s.i >= 0 && !(s.paso.que === "pantallas" || s.pasos[s.i + 1]?.que === "pantallas")) s.d.saltos++;
  s.otra = otra;

  // Lo que ha entendido desde la última vez
  const { sucesos, girado, volumen: nivel } = e.prueba;
  if (s.ultimo === null) Object.assign(s, { ultimo: sucesos.at(-1)?.n ?? 0, girado, volumen: nivel });
  for (const suceso of sucesos) if (suceso.n > s.ultimo) { s.ultimo = suceso.n; entender(suceso, ahora); }
  if (s.clic && ahora - s.clic.t > DOS_CLICS) { const c = s.clic; s.clic = null; if (c.paso === s.i && s.fase === "paso") confundir("izquierdo"); }

  const giro = girado - s.girado, cambio = nivel - s.volumen;
  Object.assign(s, { girado, volumen: nivel });
  if (giro && s.fase === "paso" && s.paso.que === "scroll") { s.scroll.va -= giro * LINEA; moverTira(); }
  else if (giro) seguido("scroll", Math.abs(giro), 0.5, ahora);
  if (cambio && s.paso?.que === "volumen") pintarVolumen();
  else if (cambio) seguido("volumen", Math.abs(cambio), 2, ahora);
}

/** El scroll y el volumen vienen a poquitos: cuenta uno por tirón, y solo si se nota. */
function seguido(que, cuanto, desde, ahora) {
  const s = prueba, clave = `sobra_${que}`, t = (s[clave] = ahora - (s[clave]?.t ?? -1e9) < 800 ? s[clave] : { suma: 0 });
  t.t = ahora;
  t.suma += cuanto;
  const parado = s.fase === "pausa" && s.paso?.que === que; // acabando el gesto que se pedía
  if (t.suma > desde && !t.dicho && !parado) { t.dicho = true; sobra(que); }
}

function entender({ que, boton }, ahora) {
  const s = prueba, p = s.paso;
  if (s.i < 0) return; // aún no ha empezado
  const hizo = que === "pulsar" ? "arrastre" : que === "doble" ? "doble" : que === "soltar" ? "soltar" : boton;
  if (hizo === "soltar") return soltar();
  if (s.fase === "pausa") {
    // El segundo clic de uno que tenía que ser suelto
    if (hizo === "izquierdo" && s.hecho === "izquierdo" && ahora - s.tHecho < DOS_CLICS) return confundir("doble", "izquierdo");
    return sobra(hizo);
  }
  if (p.que === "arrastre") {
    const [x, y] = p.px ? [p.px / innerWidth, p.py / innerHeight] : [p.x, p.y];
    if (hizo !== "arrastre") return confundir(hizo);
    if (!encima(x, y, p.lado, 20)) return onda(true, "Fuera de la ficha");
    p.cogida = { x: x * innerWidth - raton.x, y: y * innerHeight - raton.y };
    $("pieza").classList.add("cogida");
    return;
  }
  if (!DE_CLIC.includes(p.que)) return sobra(hizo);
  if (!encima(p.x, p.y, p.lado, p.lado + 80)) return sobra(hizo); // aún iba de camino
  if (!encima(p.x, p.y, p.lado, 12)) return onda(true, "Fuera del recuadro");
  if (p.que === "doble" && hizo === "izquierdo") {
    if (!s.clic) { s.clic = { t: ahora, paso: s.i }; return onda(); }
    s.clic = null;
  } else if (hizo !== p.que) return confundir(hizo);
  Object.assign(s, { hecho: p.que, tHecho: ahora });
  onda();
  salir(true);
}

function soltar() {
  const p = prueba.paso;
  if (!p?.cogida) return;
  p.cogida = null;
  $("pieza").classList.remove("cogida");
  if (enHueco(p)) return salir(true);
  onda(true, "Se ha soltado antes");
}

function sobra(que) {
  prueba.d.falsos.push({ que, paso: prueba.paso.que });
  onda(true, `${NOMBRES[que][0].toUpperCase()}${NOMBRES[que].slice(1)} que no tocaba`);
  contar();
}

function confundir(hizo, pedia = prueba.paso.que) {
  prueba.d.confundidos.push({ pedia, hizo });
  onda(true, `He entendido ${NOMBRES[hizo]}`);
  contar();
}

function contar() {
  const { falsos, confundidos } = prueba.d;
  $("contador").textContent = [falsos.length && `${falsos.length} de más`, confundidos.length && `${confundidos.length} ${confundidos.length === 1 ? "confundido" : "confundidos"}`].filter(Boolean).join(" · ");
  $("contador").classList.add("salta");
  setTimeout(() => $("contador").classList.remove("salta"), 60);
}

function onda(mala = false, texto = "") {
  const o = document.createElement("div");
  o.className = "onda" + (mala ? " mala" : "");
  if (texto) o.append(Object.assign(document.createElement("span"), { textContent: texto }));
  Object.assign(o.style, { left: `${raton.x}px`, top: `${raton.y}px` });
  o.onanimationend = () => o.remove();
  $("campo").append(o);
}

let audio = null;
function pitar(tono, dura = 0.09) {
  audio ??= new AudioContext();
  const o = audio.createOscillator(), v = audio.createGain();
  o.frequency.value = tono;
  v.gain.setValueAtTime(0.1, audio.currentTime);
  v.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + dura);
  o.connect(v).connect(audio.destination);
  o.start();
  o.stop(audio.currentTime + dura);
}

// ── Cómo ha ido ──

const fila = (texto) => Object.assign(document.createElement("li"), { innerHTML: texto }); // solo con textos de aquí

function ensenar(informe, antes) {
  const r = informe.resumen;
  $("final-titulo").textContent = r.falsos === 0 ? "Ni un clic falso" : r.falsos === 1 ? "Un clic falso" : `${r.falsos} clics falsos`;
  $("final-texto").textContent = `Has completado ${r.aciertos} de ${r.de} pasos.` + (antes ? ` La vez anterior fueron ${antes.aciertos} de ${antes.de}, con ${antes.falsos} ${antes.falsos === 1 ? "clic falso" : "clics falsos"}.` : "");
  const cifra = (n, texto, anterior, mal = n > 0) => {
    const li = fila(`<b>${n}</b><span>${texto}</span>${anterior === undefined ? "" : `<small>Antes, ${Number(anterior)}</small>`}`);
    li.className = mal ? "mal" : "bien";
    return li;
  };
  $("cifras").replaceChildren(
    cifra(r.falsos, r.falsos === 1 ? "clic falso" : "clics falsos", antes?.falsos), cifra(r.confundidos, r.confundidos === 1 ? "gesto confundido" : "gestos confundidos", antes?.confundidos),
    cifra(r.perdidas, r.perdidas === 1 ? "vez se ha perdido la mano" : "veces se ha perdido la mano", antes?.perdidas), cifra(r.saltos, r.saltos === 1 ? "salto a la otra pantalla sin querer" : "saltos a la otra pantalla sin querer", antes?.saltos),
  );
  $("consejos").replaceChildren(...informe.consejos.map(({ texto, ajuste }) => {
    const li = fila(`<p>${texto}</p>`);
    if (ajuste) {
      const b = Object.assign(document.createElement("button"), { className: "boton", textContent: "Ponlo" });
      b.onclick = () => { mandar({ ajustes: ajuste }); b.textContent = "Puesto"; b.disabled = true; };
      li.append(b);
    }
    return li;
  }));
  $("gestos").replaceChildren(...Object.entries(informe.porGesto).map(([que, x]) => {
    const li = fila(`${GESTOS[que]}<b>${x.bien} de ${x.de}</b><span>${x.segundos === null || ["pasear", "hablar"].includes(que) ? "" : `${String(x.segundos).replace(".", ",")} s`}</span>`);
    li.className = x.bien < x.de ? "flojo" : "";
    return li;
  }));
  const juntar = (lista, frase) => { const n = {}; for (const x of lista) n[frase(x)] = (n[frase(x)] ?? 0) + 1; return Object.entries(n).map(([f, c]) => (c > 1 ? `${f} (${c} veces)` : f)); };
  const detalles = [
    ...juntar(informe.falsos, (f) => `${NOMBRES[f.que]} de más en «${GESTOS[f.paso].toLowerCase()}»`),
    ...juntar(informe.confundidos, (c) => `pedía ${NOMBRES[c.pedia]} y entendió ${NOMBRES[c.hizo]}`),
  ];
  $("detalle").textContent = detalles.length ? `Lo que ha fallado: ${detalles.join(", ")}.` : "";
}

// ── Botones y ratón ──

addEventListener("mousemove", (e) => { raton = { x: e.clientX, y: e.clientY, t: performance.now() }; });
addEventListener("keydown", (e) => e.key === "Escape" && dejarlo());
document.addEventListener("fullscreenchange", () => !document.fullscreenElement && prueba && performance.now() - prueba.empezo > 1000 && dejarlo());
document.addEventListener("visibilitychange", () => document.hidden && dejarlo()); // sin la página delante no se puede seguir
$("empezar").onclick = $("otra").onclick = pedir;
conectar();
