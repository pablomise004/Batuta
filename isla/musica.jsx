// La música en la isla: carátula, por dónde va y los mandos.
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef, useState } from "react";

/** Barritas que se mueven mientras suena. No miden el sonido: solo dicen que está sonando. */
export const Ondas = ({ suena }) => <span className={`ondas ${suena ? "suenan" : ""}`} aria-hidden="true"><i /><i /><i /><i /></span>;

/** La carátula. Al cambiar de canción, la nueva entra girando por encima de la anterior. */
export function Caratula({ m, tam }) {
  const quieto = useReducedMotion();
  return (
    <div className="caratula" style={{ width: tam, height: tam, borderRadius: Math.max(5, tam * 0.16) }}>
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 17.5V6l9-2v11.5M9 17.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0zM18 15.500a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0z" /></svg>
      <AnimatePresence initial={false}>
        {m.caratula && (
          <motion.img key={m.caratula.length + m.caratula.slice(-60)} src={m.caratula} alt="" draggable={false}
            initial={quieto ? { opacity: 0 } : { opacity: 0, scale: 1.25, rotate: 8 }} animate={{ opacity: 1, scale: 1, rotate: 0 }} exit={{ opacity: 0 }}
            transition={{ duration: 0.4, ease: [0.23, 1, 0.32, 1] }} />
        )}
      </AnimatePresence>
    </div>
  );
}

export const Cancion = ({ m }) => (
  <div className="cancion">
    <b>{m.titulo || "Sin título"}</b>
    <small>{m.artista || m.app}</small>
  </div>
);

/** Por dónde va la canción, en segundos. Batuta solo avisa cuando cambia algo: entre medias se cuenta aquí. */
function useVa(m) {
  const [, otra] = useState(0);
  useEffect(() => {
    if (!m.suena) return;
    const reloj = setInterval(() => otra((n) => n + 1), 500);
    return () => clearInterval(reloj);
  }, [m.suena]);
  return Math.min(m.va + (m.suena ? (performance.now() - m.desde) / 1000 : 0), m.dura || 0);
}

const minutos = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** Una barra que se arrastra. `alMover` avisa mientras, y `alSoltar` al terminar. */
function Barra({ nombre, valor, texto, alMover, alSoltar, no }) {
  const caja = useRef(null);
  const [mia, poner] = useState(null); // mientras la tocas manda tu dedo, no lo que llega
  const espera = useRef(0);
  useEffect(() => () => clearTimeout(espera.current), []);
  const donde = (ev) => {
    const { left, width } = caja.current.getBoundingClientRect();
    return Math.min(Math.max((ev.clientX - left) / width, 0), 1);
  };
  const v = mia ?? valor;
  const mueve = (ev) => { const n = donde(ev); poner(n); alMover?.(n); };
  return (
    <div ref={caja} className={`barra ${mia !== null ? "tocada" : ""} ${no ? "no" : ""}`} role="slider" aria-label={nombre} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v * 100)} aria-valuetext={texto?.(v)}
      onPointerDown={(ev) => { if (no) return; ev.currentTarget.setPointerCapture(ev.pointerId); clearTimeout(espera.current); mueve(ev); }}
      onPointerMove={(ev) => ev.currentTarget.hasPointerCapture(ev.pointerId) && mueve(ev)}
      onPointerUp={(ev) => {
        if (mia === null) return;
        alSoltar?.(donde(ev));
        espera.current = setTimeout(() => poner(null), 700); // lo que tarda Spotify en contestar
      }}
      onPointerCancel={() => poner(null)}>
      <span className="pista"><i style={{ transform: `scaleX(${v})` }} /></span>
      <span className="charco"><i className="bolita" style={{ left: `${v * 100}%` }} /></span>
    </div>
  );
}

const Icono = ({ children }) => <svg viewBox="0 0 24 24" aria-hidden="true">{children}</svg>;
const SALTO = <path className="lleno" d="M6 6.200v11.600a.8.8 0 0 0 1.2.7L16 12.700a.8.8 0 0 0 0-1.400L7.2 5.500A.8.8 0 0 0 6 6.200zM17.5 5.500h1.200v13h-1.200z" />;

/** La tarjeta entera, con los mandos. */
export function Tarjeta({ m, pedir }) {
  const va = useVa(m);
  const [gotas, salpicar] = useState(0);
  const quieto = useReducedMotion();
  return (
    <div className="tarjeta" style={{ "--musica": m.color ?? "#d6d6d6" }}>
      <Caratula m={m} tam={92} />
      <div className="lado">
        <div className="arriba"><Cancion m={m} /><Ondas suena={m.suena} /></div>
        {m.dura > 0 && (
          <div className="tiempo">
            <Barra nombre="Por dónde va la canción" valor={va / m.dura} no={!m.mover} texto={(v) => minutos(v * m.dura)} alSoltar={(v) => pedir("ir", v * m.dura)} />
            <span>{minutos(va)}</span><span>{minutos(m.dura)}</span>
          </div>
        )}
        <div className="mandos">
          {m.mezclar !== undefined && (
            <button aria-label="Orden aleatorio" aria-pressed={m.mezclar} onClick={() => pedir("mezclar")}><Icono><path d="M4 7h3.200c1.6 0 2.6.8 3.5 2.100l2.6 3.800C14.2 14.2 15.2 17 17 17h3M4 17h3.200c1.2 0 2-.5 2.8-1.300M14 8.300C14.8 7.5 15.8 7 17 7h3M17.8 4.5 20.3 7l-2.5 2.500M17.8 14.500l2.5 2.5-2.5 2.5" /></Icono></button>
          )}
          <button aria-label="Anterior" disabled={!m.anterior} onClick={() => pedir("anterior")} className="vuelta"><Icono>{SALTO}</Icono></button>
          <button aria-label={m.suena ? "Pausar" : "Seguir"} className={`tocar ${m.suena ? "suena" : ""}`} onClick={() => { pedir("pausa"); salpicar((n) => n + 1); }}>
            <span className="charco">
              <i className="bola" />
              {gotas > 0 && !quieto && [-110, -20, 60, 160].map((grados) => (
                <motion.i key={`${gotas}-${grados}`} className="salpica" initial={{ x: 0, y: 0, scale: 1 }}
                  animate={{ x: [0, Math.cos(grados / 57.3) * 23, 0], y: [0, Math.sin(grados / 57.3) * 23, 0], scale: [1, 0.8, 0.4] }} transition={{ duration: 0.5, times: [0, 0.4, 1], ease: ["easeOut", "easeIn"] }} />
              ))}
            </span>
            <Icono><path className="lleno izq" /><path className="lleno der" /></Icono>
          </button>
          <button aria-label="Siguiente" disabled={!m.siguiente} onClick={() => pedir("siguiente")}><Icono>{SALTO}</Icono></button>
          {m.repetir !== undefined && (
            <button aria-label={{ no: "Repetir", todas: "Repitiendo todas", una: "Repitiendo esta" }[m.repetir]} aria-pressed={m.repetir !== "no"} onClick={() => pedir("repetir")}>
              <Icono><path d="M17 3.5 19.5 6 17 8.500M4.5 12V9a3 3 0 0 1 3-3h12M7 20.5 4.5 18 7 15.500M19.5 12v3a3 3 0 0 1-3 3h-12" /></Icono>
              {m.repetir === "una" && <em>1</em>}
            </button>
          )}
          {m.volumen !== undefined && (
            <div className="volumen">
              <Icono><path d="M4 9.500v5h3.500L12 18.500v-13L7.5 9.500z" />{m.volumen > 0.02 && <path d="M15.5 9.200a4 4 0 0 1 0 5.6" />}{m.volumen > 0.5 && <path d="M18 6.800a7.5 7.5 0 0 1 0 10.4" />}</Icono>
              <Barra nombre="Volumen de la música" valor={m.volumen} alMover={(v) => pedir("volumen", v)} alSoltar={(v) => pedir("volumen", v)} />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
