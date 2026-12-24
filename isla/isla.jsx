import { AnimatePresence, animate, motion, useMotionValue, useReducedMotion, useSpring } from "framer-motion";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Ajustes, Datos, useGustos } from "./ajustes.jsx";
import { ANCHO, ARRIBA, BOTON, Filtros, Fondo, HUECO, PEGADA, sitioDe } from "./liquido.jsx";
import { Cancion, Caratula, Ondas, Tarjeta } from "./musica.jsx";
import { Recuadro } from "./vista.jsx";
import { Gotas, Habla, hablando, useAltavoz } from "./voz.jsx";

// Fuera de la ventana de Electron (en un navegador, para probar) no hay a quién avisar
const ventana = window.ventana ?? { medida() {}, lista() {}, otraPantalla() {}, alCambiarPantallas() {}, latido() {}, visor: () => window.open("/"), clave: () => window.open("/#voz"), telefono: () => window.open("/#movil"), asomar() {}, carpetas() {}, alCambiarCarpetas: (aviso) => aviso({ si: true, cuantas: 2 }), alMudarse() {}, alSaludar() {}, ocultar() {}, alOcultarse() {}, estado() {}, alOrdenar() {}, arrancar() {}, alCambiarArranque() {}, alPasarPorEncima: (aviso) => (document.onclick = (ev) => aviso(!!ev.target.closest(".todo"))) };

// ── Dibujos ──

const TRAZOS = {
  clic: <path d="M9 11V5.5a1.8 1.8 0 0 1 3.6 0V11m0-1.2a1.7 1.7 0 0 1 3.3 0v1.4m0-.4a1.6 1.6 0 0 1 3.1.4V15a6 6 0 0 1-6 6c-2.6 0-4-1.100-5.200-3.200L5.300 14a1.600 1.600 0 0 1 2.700-1.700L9 13.500" />,
  arrastrar: <path d="M12 3v18M3 12h18M12 3 9.500 5.500M12 3l2.500 2.500M12 21l-2.500-2.500M12 21l2.500-2.500M3 12l2.500-2.500M3 12l2.500 2.500M21 12l-2.500-2.500M21 12l-2.500 2.500" />,
  subir: <path d="M12 20V5M6 11l6-6 6 6" />,
  bajar: <path d="M12 4v15M6 13l6 6 6-6" />,
  scroll: <path d="M12 4v16M8 8l4-4 4 4M8 16l4 4 4-4" />,
  volumen: <path d="M4 9.500v5h3.500L12 18.500v-13L7.500 9.500zM15.500 9.200a4 4 0 0 1 0 5.600M18 6.500a7.800 7.800 0 0 1 0 11" />,
  pausa: <path d="M9 6v12M15 6v12" />,
  puno: <path d="M6.500 12V8.800a1.600 1.600 0 0 1 3.200 0V8a1.600 1.600 0 0 1 3.200 0v.7a1.600 1.600 0 0 1 3.200 0v.8a1.400 1.400 0 0 1 2.800 0v3.700a5.800 5.800 0 0 1-5.800 5.800h-1.200a5.400 5.400 0 0 1-5.400-5.400V12h5.100a1.500 1.500 0 0 1 0 3H9.700" />,
  seguir: <path d="M8 5.500v13l10.500-6.500z" />,
  palma: <path d="M8 12V6.500a1.500 1.500 0 0 1 3 0V11m0-5.500a1.500 1.500 0 0 1 3 0V11m0-4a1.500 1.500 0 0 1 3 0v7a7 7 0 0 1-7 7c-2.800 0-4.300-1.300-5.400-3.400L3 14.200a1.500 1.500 0 0 1 2.600-1.500L8 15.500" />,
  ojo: <><path d="M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z" /><circle cx="12" cy="12" r="2.800" /></>,
  aviso: <path d="M12 4 2.800 20h18.400zM12 10v4.500M12 17.300v.1" />,
  teclado: <path d="M3.500 7h17a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1h-17a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1zM6.500 10.500h.1M10 10.500h.1M13.500 10.500h.1M17 10.500h.1M8 14h8" />,
  camara: <><path d="M3 7.500h11.500a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1zM15.500 11l6-3v8l-6-3" /></>,
  raton: <><rect x="6.500" y="3" width="11" height="18" rx="5.500" /><path d="M12 7v3.500" /></>,
  pantallas: <><rect x="2.5" y="5" width="11" height="9" rx="1.5" /><path d="M16.5 10h3.500a1.500 1.500 0 0 1 1.500 1.500v6a1.500 1.500 0 0 1-1.500 1.500h-8a1.500 1.500 0 0 1-1.500-1.500v-.5M6 17h2" /></>,
  ajustes: <><path d="M4 7h8M18 7h2M4 17h2M12 17h8" /><circle cx="15" cy="7" r="2.700" /><circle cx="9" cy="17" r="2.700" /></>,
  mover: <path d="M5 3.500 10 20l2.600-6.800L19.500 10.500z" />,
  cerrar: <path d="m6 6 12 12M18 6 6 18" />,
  ocultar: <path d="M3 12s3.300-6 9-6c1.600 0 3 .500 4.200 1.100M21 12s-3.300 6-9 6c-1.600 0-3-.500-4.200-1.100M9.900 9.900a3 3 0 0 0 4.200 4.200M4.500 4.500l15 15" />,
  micro: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5.500 11.500a6.500 6.500 0 0 0 13 0M12 18v3" /></>,
  salir: <path d="M12 3.500v8M7 6.500a7.500 7.500 0 1 0 10 0" />,
  telefono: <path d="M8.500 3h7A1.500 1.500 0 0 1 17 4.500v15a1.500 1.500 0 0 1-1.500 1.500h-7A1.500 1.500 0 0 1 7 19.500v-15A1.500 1.500 0 0 1 8.500 3zM11 17.800h2" />,
  carpeta: <path d="M3 8a2.500 2.500 0 0 1 2.500-2.500h3.300c.7 0 1.300.300 1.800.800l1 1.200h6.900A2.500 2.500 0 0 1 21 10v6.500a2.500 2.500 0 0 1-2.500 2.500h-13A2.500 2.500 0 0 1 3 16.500zM12 11v5M9.500 13.500h5" />,
  musica: <path d="M9 17.5V6l9-2v11.5M9 17.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM18 15.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z" />,
};
// La batuta es la del icono de la aplicación (la hace instalar/icono.py)
const Dibujo = ({ de }) => de === "batuta" ? <img className="batuta" src="/web/batuta.png" alt="" /> : <svg viewBox="0 0 24 24" aria-hidden="true">{TRAZOS[de]}</svg>;

// ── Qué se dice en cada situación ──

const LADOS = { izquierda: "la izquierda", derecha: "la derecha", arriba: "arriba", abajo: "abajo" };
const COLOR = { izquierdo: "var(--indice)", derecho: "var(--corazon)", rueda: "var(--anular)" };
const CLICS = { izquierdo: "Clic", derecho: "Clic derecho", rueda: "Clic de rueda" };
// Estas son pasajeras muchas veces: solo se dicen si duran un poco
const SIN_PRISA = { libre: 900, palma: 350, sin_mano: 400, cerca: 800, lejos: 800, canto: 800, borde: 200, reanudando: 130 };
// Cuando no hay nada que contar dice esto: así la isla no encoge y crece a cada momento
const NORMAL = { icono: "mover", titulo: "Moviendo", tono: "var(--acento)" };

function contar(e) {
  const { codigo, borde, espera } = e.aviso;
  const lado = LADOS[borde] ?? "un lado";
  const verde = COLOR.izquierdo;
  switch (codigo) {
    case "esperando": return { icono: "clic", titulo: "Clic", nota: "Mantén para arrastrar", tono: verde, carga: espera };
    case "doble": return { icono: "clic", titulo: "Doble clic", tono: verde };
    case "armado": return { icono: "arrastrar", titulo: "Ya puedes arrastrar", nota: "Separa los dedos para soltar", tono: verde };
    case "arrastrando": return { icono: "arrastrar", titulo: "Arrastrando", nota: "Separa los dedos para soltar", tono: verde };
    case "derecho": case "casi_derecho": return { icono: "clic", titulo: "Clic derecho", tono: COLOR.derecho };
    case "rueda": case "casi_rueda": return { icono: "clic", titulo: "Clic de rueda", tono: COLOR.rueda };
    case "scroll": {
      const v = e.scroll.velocidad;
      return { icono: v > 0 ? "subir" : v < 0 ? "bajar" : "scroll", titulo: v > 0 ? "Subiendo" : v < 0 ? "Bajando" : "Scroll", nota: v ? null : "Dedos arriba o abajo", tono: "var(--acento)" };
    }
    case "volumen": return { icono: "volumen", titulo: "Volumen", nota: e.volumen == null ? "Gira la mano" : `${e.volumen} %`, tono: "var(--acento)" };
    case "borde": return { icono: "aviso", titulo: "Te sales de la cámara", nota: `Por ${lado}`, tono: "var(--acento)" };
    case "fuera": return { icono: "aviso", titulo: "Se ha salido la mano", nota: `Por ${lado}`, tono: "var(--acento)" };
    case "cerca": return { icono: "aviso", titulo: "Muy cerca", nota: "Aleja un poco la mano", tono: "var(--acento)" };
    case "lejos": return { icono: "aviso", titulo: "Muy lejos", nota: "Acerca un poco la mano", tono: "var(--acento)" };
    case "canto": return { icono: "palma", titulo: "Mano de lado", nota: "Ponla más de frente", tono: "var(--acento)" };
    case "palma": return { icono: "palma", titulo: "Recolocando", nota: "El cursor espera" };
    case "libre": return { icono: "clic", titulo: "Estira el índice", nota: "Para mover el cursor" };
    case "sin_mano": return { icono: "palma", titulo: "Sin mano", nota: e.manda && e.manos?.length ? `Solo manda la ${e.manda}` : null };
    case "pausando": return { icono: "puno", titulo: "Mantén el puño", nota: "Para pausar", tono: "var(--acento)", carga: espera };
    case "reanudando": return { icono: "puno", titulo: "Mantén el puño", nota: "Para seguir", tono: "var(--acento)", carga: espera };
    case "pausado": case "sigue_pausado": return { icono: "pausa", titulo: "En pausa" };
    case "reanudado": return { icono: "seguir", titulo: "En marcha", tono: verde };
    case "relevo": return { icono: "palma", titulo: "Cambio de mano", nota: e.aviso.texto };
    case "escribiendo": return { icono: "teclado", titulo: "Escribiendo", nota: "Las manos descansan" };
    default: return null;
  }
}

const ESTADOS = {
  apagada: { icono: "batuta", titulo: "Batuta", nota: "Cámara apagada" },
  abriendo: { icono: "cargando", titulo: "Encendiendo la cámara…" },
  error: { icono: "aviso", titulo: "La cámara no funciona", nota: "El motivo está en Ajustes, Por dentro", tono: "var(--acento)" },
  desconectada: { icono: "cargando", titulo: "Esperando a Batuta…" },
};

// ── Conexión ──

function useBatuta() {
  const [estado, poner] = useState({ camara: "desconectada" });
  const [musica, sonar] = useState({ hay: false });
  const [voz, hablar] = useState({ que: "apagada" });
  const [telefono, ponerTelefono] = useState(null); // el nombre del móvil que está conectado
  const [audio, decir] = useState(null);
  const canal = useRef(null);
  const foto = useRef(null);
  const oculta = useRef(false); // sin nadie que la vea, no se dibuja nada
  useEffect(() => {
    let vivo = true, visto = "";
    ventana.alOcultarse((si) => (oculta.current = si));
    const conectar = () => {
      const c = (canal.current = new WebSocket(`ws://${location.host}/canal?isla`));
      c.binaryType = "arraybuffer";
      c.onopen = () => ventana.latido();
      c.onmessage = async ({ data }) => {
        if (typeof data === "string") {
          const llega = JSON.parse(data);
          if (llega.musica) sonar({ ...llega.musica, desde: performance.now() });
          if (llega.voz) hablar(llega.voz);
          if (llega.movil) ponerTelefono(llega.movil.moviles.find((m) => m.conectado)?.nombre ?? null);
          if (llega.audio) decir({ mp3: llega.audio });
          if (llega.carpeta) ventana.carpetas(llega.carpeta);
          return;
        }
        const largo = new DataView(data).getUint32(0, true);
        const nuevo = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, largo)));
        const importa = `${nuevo.camara} ${nuevo.raton}`;
        if (oculta.current && importa === visto) return;
        visto = importa;
        const llega = data.byteLength > 4 + largo
          ? await createImageBitmap(new Blob([new Uint8Array(data, 4 + largo)], { type: "image/jpeg" }))
          : null;
        foto.current?.close();
        foto.current = llega;
        poner(nuevo);
      };
      c.onclose = () => {
        if (!vivo) return;
        poner({ camara: "desconectada" });
        hablar({ que: "apagada" });
        setTimeout(conectar, 1000);
      };
    };
    conectar();
    const reloj = setInterval(() => canal.current.readyState === WebSocket.OPEN && ventana.latido(), 1000);
    return () => { vivo = false; clearInterval(reloj); canal.current.close(); };
  }, []);
  const mandar = useCallback((orden) => canal.current?.readyState === WebSocket.OPEN && canal.current.send(JSON.stringify(orden)), []);
  useAltavoz(audio, voz.que, mandar);
  return [estado, mandar, foto, musica, voz, telefono];
}

/** La vista de ahora. Las situaciones pasajeras esperan un poco, y los clics se quedan un momento. */
function useVista(e) {
  const memoria = useRef({ codigo: null, desde: 0, ultimo: null, clic: null });
  const m = memoria.current;
  const ahora = performance.now();
  if (e.camara !== "encendida") {
    Object.assign(m, { codigo: null, ultimo: null, clic: null, vista: ESTADOS.abriendo });
    return [ESTADOS[e.camara] ?? ESTADOS.apagada, null, false];
  }
  if (e.aviso.codigo !== m.codigo) Object.assign(m, { codigo: e.aviso.codigo, desde: ahora });
  const nuevo = e.eventos.at(-1);
  if (m.ultimo === null) m.ultimo = nuevo?.id ?? 0;
  else if (nuevo && nuevo.id > m.ultimo) Object.assign(m, { ultimo: nuevo.id, clic: { ...nuevo, t: ahora, tono: COLOR[nuevo.boton] } });
  if (m.clic && ahora - m.clic.t > 700) m.clic = null;

  let vista = ahora - m.desde < (SIN_PRISA[m.codigo] ?? 0) ? m.vista : contar(e);
  if (!vista && m.clic) vista = { icono: "clic", titulo: CLICS[m.clic.boton], tono: COLOR[m.clic.boton] };
  m.vista = vista ?? NORMAL; // mientras no está claro lo siguiente, se queda lo de antes
  return [m.vista, m.clic, ahora - m.desde > YA_LO_SABES];
}

/** Si hay mano que enseñar. Un parpadeo de la cámara no cuenta, y al salirse se queda un momento para ver por dónde. */
function useHayMano(e) {
  const vista = useRef(-1e9);
  const ahora = performance.now();
  if (e.manos?.some((m) => m.principal || !e.manda || m.lado === e.manda) && e.aviso.codigo !== "escribiendo") vista.current = ahora;
  return ahora - vista.current < (e.aviso?.codigo === "fuera" ? YA_LO_SABES : 1000);
}

// ── Piezas ──

const SALIDA = [0.23, 1, 0.32, 1];
// Minimizada solo se dice con palabras lo que hay que saber ya; lo demás se ve en el dibujo
const URGE = new Set(["borde", "fuera", "cerca", "lejos", "canto", "pausando", "reanudando", "pausado", "relevo"]);
const YA_LO_SABES = 4000; // pasado este rato sobra el texto: si la mano no vuelve es que no la estás usando
const ASOMA = 3200; // al cambiar de canción, la isla se abre este rato para decir cuál es

/** Lo que aparece y desaparece haciendo sitio: la isla crece y encoge con ello. */
const Hueco = ({ ancho, quieto, children }) => (
  <motion.div className="hueco" initial={{ width: 0, opacity: 0 }} animate={{ width: ancho, opacity: 1 }} exit={{ width: 0, opacity: 0 }}
    transition={quieto ? { duration: 0 } : { width: { duration: 0.26, ease: SALIDA }, opacity: { duration: 0.14 } }}>{children}</motion.div>
);

/** El puño que hay que mantener: el aro se llena y la mano aprieta. Al completarlo, pausa o sigue. */
const Puno = ({ carga }) => (
  <span className="puno" style={{ "--carga": carga }}>
    <svg className="aro" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" /><circle cx="20" cy="20" r="18" pathLength="100" /></svg>
    <Dibujo de="puno" />
  </span>
);

const Gotitas = () => <span className="gotitas" aria-hidden="true"><i /><i /><i /></span>;

function Texto({ vista }) {
  return (
    <div>
      <b>{vista.titulo}</b>
      {vista.carga > 0.25 && vista.icono !== "puno" ? (
        <div className="carga" style={{ "--tono": vista.tono }}><i style={{ transform: `scaleX(${vista.carga})` }} /></div>
      ) : vista.nota && <small>{vista.nota}</small>}
    </div>
  );
}

/** Con el scroll, dónde están los dedos respecto al centro: una gota que se separa de él. Gris, parado. */
const Palanca = ({ donde, va }) => (
  <div className={`palanca charco ${va ? "va" : ""}`}><i /><i style={{ transform: `translateY(${-donde * 20}px)` }} /></div>
);

/** La ruedecita del volumen: el arco dice cuánto hay y la marca gira con tu mano. */
const Ruedecita = ({ nivel }) => (
  <svg className="ruedecita" viewBox="0 0 48 48" aria-hidden="true">
    <path className="pista" d="M11.300 36.700a18 18 0 1 1 25.400 0" pathLength="100" />
    <path className="nivel" d="M11.300 36.700a18 18 0 1 1 25.400 0" pathLength="100" style={{ strokeDashoffset: 100 - nivel }} />
    <g style={{ transform: `rotate(${nivel * 2.7 - 135}deg)` }}><circle className="tapa" cx="24" cy="24" r="11.500" /><path className="marca" d="M24 15.500v4.500" /></g>
  </svg>
);

// ── La isla ──

function Isla() {
  const [e, mandar, foto, sonido, voz, telefono] = useBatuta();
  const [vista, clic, sabido] = useVista(e);
  const [gustos, cambiar] = useGustos();
  const hayMano = useHayMano(e);
  const [abierto, abrir] = useState(null); // null, "botones" o "ajustes"
  const [mudando, mudar] = useState(false);
  const [oculta, esconder] = useState(false);
  const [arranque, saberArranque] = useState(null); // null: no se puede elegir
  const [carpetas, contarCarpetas] = useState(null); // { si, cuantas }
  const [medida, medir] = useState({ width: 44, height: 44 });
  const [panel, medirPanel] = useState({ ancho: 428, alto: 400 });
  const [pantallas, contarPantallas] = useState(1);
  const [encima, pasar] = useState(null); // botón que tiene el cursor encima
  const dentro = useRef(null), dentroPanel = useRef(null);
  const quieto = useReducedMotion();
  const encendida = e.camara === "encendida";
  const musica = gustos.musica === "nada" ? { hay: false } : sonido;
  const pedir = useCallback((orden, valor) => mandar({ musica: orden, valor }), []);
  const [asoma, asomar] = useState(false);
  const habla = hablando(voz);
  // Pequeña, mientras solo te escucha o piensa: crece cuando tiene algo que decirte
  const escucha = gustos.isla === "mini" && (voz.que === "oyendo" || voz.que === "pensando");
  const grande = habla && !escucha;
  const mini = gustos.isla === "mini" && !abierto && !asoma && !grande;
  // Un recuadro vacío no dice nada. Con los ajustes abiertos se ve siempre, para elegir
  const conRecuadro = encendida && ((hayMano && (!e.pausado || gustos.enPausa)) || abierto === "ajustes");
  const arriba = oculta && !habla ? -(medida.height + 30) : mini ? PEGADA : ARRIBA;

  // La isla nace como una gota que cae de arriba, y crece y encoge hasta lo que mide su contenido
  const muelle = quieto ? { stiffness: 1e4, damping: 200 } : { stiffness: 330, damping: 25 };
  const ancho = useSpring(44, muelle), alto = useSpring(44, muelle);
  const caida = useSpring(quieto ? arriba : -60, { stiffness: 260, damping: 20 });
  const aplasta = useMotionValue(1);
  const sitio = useRef(arriba);
  const pegada = useRef(mini); // arriba del todo se pasa mucho con el ratón: ahí se espera un poco más
  pegada.current = mini;
  sitio.current = arriba;
  useEffect(() => caida.set(arriba), [arriba]);

  useLayoutEffect(() => {
    const o = new ResizeObserver(() => {
      const { offsetWidth: width, offsetHeight: height } = dentro.current;
      medir({ width, height });
    });
    o.observe(dentro.current);
    return () => o.disconnect();
  }, []);
  useEffect(() => {
    const espera = setTimeout(() => { ancho.set(medida.width); alto.set(medida.height); }, ancho.get() === 44 && !quieto ? 260 : 0);
    return () => clearTimeout(espera);
  }, [medida]);
  useLayoutEffect(() => {
    if (abierto !== "ajustes") return;
    const o = new ResizeObserver(() => medirPanel((p) => ({ ...p, alto: dentroPanel.current?.offsetHeight ?? p.alto })));
    o.observe(dentroPanel.current);
    return () => o.disconnect();
  }, [abierto]);

  useEffect(() => ventana.asomar(habla), [habla]); // aunque esté oculta, al hablarle sale

  // Hasta dónde llega la isla: ahí los clics son suyos, y fuera la atraviesan
  const conSpotify = gustos.musica !== "nada" && !musica.hay;
  const conVoz = voz.que !== "apagada" && voz.que !== "sin_clave";
  const cuantos = 4 + conSpotify + conVoz; // botones que gotean de la isla
  const filaBotones = cuantos * (BOTON.ancho + HUECO) - HUECO;
  useEffect(() => {
    const cuelga = abierto === "ajustes" ? panel.alto + HUECO : abierto ? BOTON.alto + HUECO : 0;
    const manga = abierto === "ajustes" ? panel.ancho : abierto ? filaBotones : 0;
    ventana.medida(Math.max(medida.width, manga), arriba + medida.height + cuelga);
    if (!abierto) pasar(null);
  }, [medida, abierto, panel, arriba, filaBotones]);

  useEffect(() => {
    let espera = 0;
    ventana.alPasarPorEncima((si) => {
      clearTimeout(espera);
      // Un respiro antes de abrir, para que no salte si el cursor solo pasa por encima.
      // Los ajustes no se cierran al salir: se cierran con su botón.
      espera = setTimeout(() => abrir((a) => (a === "ajustes" ? a : si ? "botones" : null)), si ? (pegada.current ? 220 : 140) : 320);
    });
    ventana.alCambiarPantallas(contarPantallas);
    ventana.alOcultarse((si) => { esconder(si); if (si) abrir(null); });
    ventana.alCambiarArranque(saberArranque);
    ventana.alCambiarCarpetas(contarCarpetas);
    ventana.alOrdenar(mandar);
    ventana.lista();
    ventana.alMudarse((llega) => mudar(!llega));
    ventana.alSaludar(() => {
      caida.set(sitio.current + 26);
      setTimeout(() => caida.set(sitio.current), 130);
    });
  }, []);

  // Con la canción nueva asoma un momento, salvo que estés moviendo el ratón con la mano
  const cancion = musica.hay && musica.suena ? `${musica.titulo}|${musica.artista}` : null;
  const oida = useRef(null);
  useEffect(() => {
    if (!cancion || cancion === oida.current) return;
    const primera = oida.current === null;
    oida.current = cancion;
    if (primera || e.raton) return;
    asomar(true);
    const espera = setTimeout(() => asomar(false), ASOMA);
    return () => { clearTimeout(espera); asomar(false); };
  }, [cancion]);
  useEffect(() => { if (gustos.musica !== "nada") pedir("solo", gustos.musica === "spotify" ? 1 : 0); }, [gustos.musica, e.camara === "desconectada"]);

  const conImagen = conRecuadro && (gustos.vista === "camara" || gustos.vista === "tenue"); // sin recuadro, ni se prepara
  useEffect(() => { mandar({ imagen: conImagen }); }, [conImagen, e.camara === "desconectada"]);

  useEffect(() => {
    if (clic && !quieto) animate(aplasta, [1, 0.965, 1.012, 1], { duration: 0.34 });
  }, [clic?.id]);

  useEffect(() => { ventana.estado(e.camara, !!e.raton); }, [e.camara, e.raton]);

  const botones = [
    { icono: "camara", texto: "Cámara", si: encendida, no: e.camara === "abriendo" || e.camara === "desconectada", hacer: () => mandar({ camara: !encendida }) },
    { icono: "raton", texto: "Mover ratón", si: !!e.raton, no: !encendida, hacer: () => mandar({ raton: !e.raton }) },
    ...(conVoz ? [{ icono: "micro", texto: "Hablar", si: voz.que === "oyendo", no: voz.que.startsWith("sin_"), hacer: () => mandar({ voz: "hablar" }) }] : []),
    ...(conSpotify ? [{ icono: "musica", texto: "Spotify", no: e.camara === "desconectada", hacer: () => pedir("abrir") }] : []),
    { icono: "ajustes", texto: "Ajustes", hacer: () => abrir("ajustes") },
    { icono: "ocultar", texto: "Ocultar", hacer: ventana.ocultar },
  ];
  const cerrarAjustes = useCallback(() => abrir("botones"), []);
  const ajustar = useCallback((ajustes) => mandar({ ajustes }), []);
  const salir = useCallback(() => mandar({ cerrar: true }), []);
  const responder = useCallback((que) => mandar({ voz: que }), []);
  const gustarVoz = useCallback((gustos_voz) => mandar({ gustos_voz }), []);

  const tono = vista.tono ?? "var(--texto2)";
  const dibujo = (
    <AnimatePresence mode="popLayout" initial={false}>
      <motion.span key={vista.icono} className="icono" style={{ color: tono }}
        initial={{ opacity: 0, scale: 0.7, rotate: quieto ? 0 : -18 }} animate={{ opacity: 1, scale: 1, rotate: 0 }} exit={{ opacity: 0, scale: 0.7, transition: { duration: 0.1 } }}
        transition={quieto ? { duration: 0 } : { type: "spring", stiffness: 420, damping: 20 }}>
        {vista.icono === "cargando" ? <Gotitas /> : vista.icono === "puno" ? <Puno carga={vista.carga} /> : <Dibujo de={vista.icono} />}
      </motion.span>
    </AnimatePresence>
  );

  // Siempre a la vista: si alguien puede mandar desde fuera, se tiene que saber
  const conectado = telefono && <span className="telefono" role="img" aria-label={`Conectado: ${telefono}`} title={`Conectado: ${telefono}`}><Dibujo de="telefono" /></span>;

  return (
    <motion.div className={`todo ${mudando ? "mudando" : ""} ${oculta && !habla ? "dormida" : ""}`} style={{ scale: aplasta }}>
      <Fondo {...{ ancho, alto, caida, medida, abierto, panel, clic, encima, tono, mini }} cuantas={cuantos}
        carga={e.aviso?.codigo === "arrastrando" || e.aviso?.codigo === "armado" ? 1 : vista.icono === "puno" ? 0 : vista.carga ?? 0} />

      <motion.div className="isla" style={{ width: ancho, height: alto, y: caida }}>
        <div className={`dentro ${mini ? "mini-isla" : ""}`} ref={dentro} style={{ "--musica": musica.color ?? "#d6d6d6" }}>
          {grande ? (
            <motion.div key="habla" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.18, delay: quieto ? 0 : 0.05 }}><Habla v={voz} responder={responder} /></motion.div>
          ) : mini ? (
            <motion.div key="mini" className="fila" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.18, delay: quieto ? 0 : 0.08 }}>
              <AnimatePresence initial={false}>
                {conRecuadro && <Hueco key="recuadro" ancho={72} quieto={quieto}><Recuadro e={e} foto={foto} modo={gustos.vista} mini /></Hueco>}
              </AnimatePresence>
              {escucha ? <div className="senal voz" title={voz.que === "pensando" ? "Pensando" : "Te escucho"}><Gotas que={voz.que} nivel={voz.nivel} /></div>
                : (encendida || !musica.hay || vista !== ESTADOS.apagada) && <div className="senal">{dibujo}</div>}
              <AnimatePresence mode="popLayout" initial={false}>
                {((URGE.has(e.aviso?.codigo) && vista.titulo !== NORMAL.titulo && !sabido) || vista === ESTADOS.error) && (
                  <motion.b key={vista.titulo} className="urge" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, filter: quieto ? "none" : "blur(4px)" }} transition={{ duration: 0.16 }}>{vista.titulo}</motion.b>
                )}
              </AnimatePresence>
              {vista.icono === "volumen" && e.volumen != null && <b className="cuanto">{e.volumen} %</b>}
              {musica.hay && <><Caratula m={musica} tam={20} /><Ondas suena={musica.suena} /></>}
              {conectado}
            </motion.div>
          ) : <motion.div key="entera" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.2, delay: quieto ? 0 : 0.05 }}>
          {(encendida || !musica.hay || vista !== ESTADOS.apagada) && <div className="fila">
            <AnimatePresence initial={false}>
              {conRecuadro && <Hueco key="recuadro" ancho={gustos.grande ? 224 : 128} quieto={quieto}><Recuadro e={e} foto={foto} modo={gustos.vista} grande={gustos.grande} /></Hueco>}
            </AnimatePresence>
            <div className="senal">{dibujo}</div>
            <div className={`texto ${encendida ? "fijo" : ""}`} role="status">
              <AnimatePresence mode="popLayout" initial={false}>
                <motion.div key={vista.titulo}
                  initial={quieto ? { opacity: 0 } : { opacity: 0, y: 14, filter: "blur(5px)" }}
                  animate={quieto ? { opacity: 1 } : { opacity: 1, y: 0, filter: "blur(0px)" }}
                  exit={quieto ? { opacity: 0 } : { opacity: 0, y: -12, filter: "blur(5px)", transition: { duration: 0.12 } }}
                  transition={{ duration: 0.24, ease: SALIDA }}>
                  <Texto vista={vista} />
                </motion.div>
              </AnimatePresence>
            </div>
            {encendida && e.aviso.codigo === "scroll" && <Palanca donde={e.scroll.palanca} va={!!e.scroll.velocidad} />}
            {encendida && e.aviso.codigo === "volumen" && e.volumen != null && <Ruedecita nivel={e.volumen} />}
            {encendida && musica.hay && abierto !== "botones" && <div className="al-lado"><Caratula m={musica} tam={44} /><Ondas suena={musica.suena} /></div>}
            {conectado}
          </div>}
          {musica.hay && !encendida && abierto !== "botones" && <div className="fila sonando"><Caratula m={musica} tam={48} /><Cancion m={musica} /><Ondas suena={musica.suena} />{conectado}</div>}
          {musica.hay && abierto === "botones" && <Tarjeta m={musica} pedir={pedir} />}
          {encendida && gustos.datos.length > 0 && <Datos e={e} cuales={gustos.datos} />}
          </motion.div>}
        </div>
      </motion.div>

      <AnimatePresence>
        {abierto === "botones" && botones.map((b, i) => {
          const { x, y, width, height } = sitioDe(i, cuantos, "botones", medida.height, panel);
          return (
            <motion.button key={b.icono} className="boton" style={{ left: x, top: y, width, height }} onClick={b.hacer} disabled={b.no}
              aria-pressed={b.si} onPointerEnter={() => pasar(i)} onPointerLeave={() => pasar(null)}
              initial={{ opacity: 0, y: quieto ? 0 : -16 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.08 } }}
              transition={{ duration: 0.22, delay: quieto ? 0 : 0.09 + i * 0.035, ease: SALIDA }}>
              <Dibujo de={b.icono} />{b.texto}
            </motion.button>
          );
        })}
        {abierto === "ajustes" && (
          <motion.section key="ajustes" className="panel" aria-label="Ajustes" style={{ left: (ANCHO - panel.ancho) / 2, top: ARRIBA + medida.height + HUECO, width: panel.ancho }}
            initial={{ opacity: 0, y: quieto ? 0 : -10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.08 } }}
            transition={{ duration: 0.24, delay: quieto ? 0 : 0.16, ease: SALIDA }}>
            <div className="dentro-panel" ref={dentroPanel}>
              <Ajustes gustos={gustos} cambiar={cambiar} pantallas={pantallas} Dibujo={Dibujo} alCerrar={cerrarAjustes} porDentro={ventana.visor} otraPantalla={ventana.otraPantalla} salir={salir} alReves={e.ajustes?.al_reves ?? false} mano={e.ajustes?.mano ?? "derecha"} ajustar={ajustar} arranque={arranque} arrancar={ventana.arrancar} voz={voz.que} clave={!!voz.clave} gustosVoz={voz.gustos} gustarVoz={gustarVoz} ponerClave={ventana.clave} alMovil={ventana.telefono} carpetas={carpetas} mandarCarpetas={ventana.carpetas} />
            </div>
          </motion.section>
        )}
      </AnimatePresence>
    </motion.div>
  );
}

createRoot(document.getElementById("raiz")).render(<><Filtros /><Isla /></>);
