// Lo que se ve al hablar con Batuta: que te escucha, lo que ha entendido, lo que contesta y lo que pregunta.
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useRef } from "react";

const ACTIVA = new Set(["oyendo", "pensando", "hablando", "pregunta", "cuenta"]);
export const hablando = (v) => ACTIVA.has(v.que);
const SALIDA = [0.23, 1, 0.32, 1];

/** Cuatro gotas que se estiran con tu voz y se funden entre ellas. Al contestar, se mueven solas. */
export function Gotas({ que, nivel = 0 }) {
  const oye = que === "oyendo" || que === "pregunta";
  return (
    <span className={`voces charco ${que}`} aria-hidden="true">
      {[0.55, 1, 0.8, 0.45].map((parte, i) => <i key={i} style={oye ? { transform: `scaleY(${1 + nivel * parte * 2.6})` } : undefined} />)}
    </span>
  );
}

const Cuenta = ({ quedan, de }) => (
  <span className="cuenta-atras">
    <svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="18" /><circle cx="20" cy="20" r="18" pathLength="100" style={{ strokeDashoffset: 100 - ((quedan - 1) / de) * 100 }} /></svg>
    <b>{quedan}</b>
  </span>
);

export function Habla({ v, responder }) {
  const quieto = useReducedMotion();
  const pregunta = v.que === "pregunta" || (v.que === "hablando" && v.di);
  const texto = v.que === "oyendo" ? (v.sigue ? "Te sigo escuchando" : "Te escucho") : v.que === "pensando" ? v.oido ?? "Un momento…" : v.que === "cuenta" ? `${v.texto} ${v.quedan} s` : v.texto;
  return (
    <div className={`habla ${v.mal ? "mal" : ""}`}>
      <div className="fila">
        <div className="senal voz">{v.que === "cuenta" ? <Cuenta {...v} /> : <Gotas que={v.que} nivel={v.nivel} />}</div>
        <div className="dicho" role="status">
          {v.que === "hablando" && v.oido && <small className="tuyo">{v.oido}</small>}
          <AnimatePresence mode="popLayout" initial={false}>
            <motion.p key={v.que === "cuenta" ? "cuenta" : texto} initial={quieto ? { opacity: 0 } : { opacity: 0, y: 10, filter: "blur(4px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, transition: { duration: 0.08 } }} transition={{ duration: 0.24, ease: SALIDA }}>{texto}</motion.p>
          </AnimatePresence>
          {pregunta && <small>Di «{v.di}» o elige</small>}
        </div>
      </div>
      {(pregunta || v.que === "cuenta") && (
        <div className="responde">
          {pregunta && <button onClick={() => responder("si")} disabled={v.que !== "pregunta"}>Sí</button>}
          <button className="no" onClick={() => responder(v.que === "hablando" ? "callar" : "no")}>{pregunta ? "No" : "No, espera"}</button>
        </div>
      )}
    </div>
  );
}

/** Lo que contesta en alto. Se calla en cuanto deja de tocarle hablar, y avisa al acabar. */
export function useAltavoz(audio, que, mandar) {
  const suena = useRef(null);
  useEffect(() => {
    if (!audio) return;
    const a = (suena.current = new Audio(`data:audio/mpeg;base64,${audio.mp3}`));
    const fin = () => mandar({ voz: "callado" });
    a.onended = a.onerror = fin;
    a.play().catch(fin);
    return () => a.pause();
  }, [audio]);
  useEffect(() => { if (que !== "hablando" && que !== "cuenta") suena.current?.pause(); }, [que]);
}
