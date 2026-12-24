// Las carpetas del escritorio. Cerrada, una baldosa con sus aplicaciones en pequeño. Al pasar por encima se
// derrama: la baldosa se estira hasta ser la cabecera y cada aplicación sale de ella como una gota.
// Los fondos van en una capa líquida (ver liquido.jsx) y lo demás encima, moviéndose con los mismos muelles.
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Filtros } from "./liquido.jsx";

const nada = () => {};
// Fuera de Batuta (en un navegador, para probar) no hay ventana a la que pedir nada
const escritorio = window.escritorio ?? new Proxy({}, { get: () => nada });

const LADO = 84, ANCHO = 90, ALTO = 104, HUECO = 14, CABEZA = 46, ICONO = 50;
const BORDE = 34; // lo que la capa líquida sobresale: el filtro necesita sitio alrededor
const LISTA = { ancho: 352, alto: 400 };
const ABRE = 90, CIERRA = 260; // milisegundos encima antes de abrirse, y fuera antes de recogerse
const TONOS = { neutro: "#8b8b8b", ambar: "#ffb224", coral: "#ff7a50", rosa: "#ff7196", violeta: "#a78bff", azul: "#4db2ff", turquesa: "#35d0d6", verde: "#2ddaa0" };
const FUERTE = { type: "spring", stiffness: 330, damping: 25 }, RECOGE = { type: "spring", stiffness: 420, damping: 36 };

const TRAZOS = {
  mas: "M12 5v14M5 12h14",
  lapiz: "M5 19l.8-3.800L16.200 4.800a1.600 1.600 0 0 1 2.300 0l.7.700a1.600 1.600 0 0 1 0 2.300L8.800 18.200z",
  hecho: "M5 12.500l4.500 4.500L19 7.500",
  quitar: "m7.500 7.500 9 9M16.500 7.500l-9 9",
  basura: "M4.500 7h15M9.500 7V4.500h5V7M6.500 7l.9 12.500h9.200L17.500 7M10.200 10.500v5.500M13.800 10.500v5.500",
  pantallas: "M4 5h8a1.500 1.500 0 0 1 1.500 1.500v6A1.500 1.500 0 0 1 12 14H4a1.500 1.500 0 0 1-1.500-1.500v-6A1.500 1.500 0 0 1 4 5zM16.500 10H20a1.500 1.500 0 0 1 1.500 1.500v6A1.500 1.500 0 0 1 20 19h-8a1.500 1.500 0 0 1-1.500-1.500V17",
  lupa: "M10.500 4a6.500 6.500 0 1 1 0 13 6.500 6.500 0 0 1 0-13zM15.300 15.300 20 20",
};
const Dibujo = ({ de }) => <svg viewBox="0 0 24 24" aria-hidden="true"><path d={TRAZOS[de]} /></svg>;

const Icono = ({ cosa }) => cosa.icono ? <img src={cosa.icono} alt="" draggable="false" /> : <span className="inicial">{cosa.nombre.trim()[0]?.toUpperCase()}</span>;

/** Dónde cae cada cosa con la carpeta abierta. Crece hacia donde haya sitio, y la cabecera se queda junto a la baldosa. */
function plano(c, cuantas, editando, listando, area) {
  let columnas = Math.max(cuantas <= 4 ? 2 : cuantas <= 9 ? 3 : cuantas <= 16 ? 4 : cuantas <= 30 ? 5 : 7, editando ? 3 : 2);
  let filas = Math.max(Math.ceil(cuantas / columnas), 1);
  let ancho = columnas * (ANCHO + HUECO) - HUECO, alto = CABEZA + HUECO + filas * (ALTO + HUECO) - HUECO + (editando ? CABEZA + HUECO : 0);
  if (listando) [ancho, alto] = [LISTA.ancho, CABEZA + HUECO + LISTA.alto];
  const cabe = (sitio, largo, total) => (sitio + largo <= total - 14 ? sitio : Math.max(sitio + LADO - largo, 14));
  const x = cabe(c.x, ancho, area.ancho), y = cabe(c.y, alto, area.alto);
  const sube = y + alto / 2 < c.y; // hacia arriba: la cabecera, abajo
  const cabeza = { x, y: sube ? y + alto - CABEZA : y, width: ancho, height: CABEZA };
  const arriba = sube ? y : y + CABEZA + HUECO;
  const celda = (i) => {
    const fila = Math.floor(i / columnas);
    return { x: x + (i % columnas) * (ANCHO + HUECO), y: arriba + fila * (ALTO + HUECO), width: ANCHO, height: ALTO };
  };
  const hasta = arriba + filas * (ALTO + HUECO);
  return { x, y, ancho, alto, cabeza, celda, columnas, filas, arriba, pie: { x, y: hasta, width: ancho, height: CABEZA }, lista: { x, y: arriba, width: LISTA.ancho, height: LISTA.alto } };
}

/** Las miniaturas de la baldosa: cuatro grandes, o nueve pequeñas. Las demás esperan escondidas detrás. */
function miniatura(c, i, cuantas) {
  const n = cuantas <= 4 ? 2 : 3, lado = n === 2 ? 27 : 19, entre = n === 2 ? 7 : 5;
  const margen = (LADO - n * lado - (n - 1) * entre) / 2;
  if (i >= n * n) return { x: c.x + LADO / 2 - ICONO / 2, y: c.y + LADO / 2 - ICONO / 2, scale: 0.3, opacity: 0 };
  const x = c.x + margen + (i % n) * (lado + entre), y = c.y + margen + Math.floor(i / n) * (lado + entre);
  return { x: x + (lado - ICONO) / 2, y: y + (lado - ICONO) / 2, scale: lado / ICONO, opacity: 1 };
}

const dentroDe = (p, r) => p.x >= r.x && p.x <= r.x + r.width && p.y >= r.y && p.y <= r.y + r.height;

const Carpeta = memo(function Carpeta({ c, modo, aparte, poner, area, pantallas, programas, alMedir }) {
  // modo: null (cerrada), "abierta", "editar" o "lista"
  const quieto = useReducedMotion();
  const abierta = modo !== null, editando = modo === "editar", listando = modo === "lista";
  const [encima, pasar] = useState(null);
  const [cae, caer] = useState(false); // le están soltando algo
  const [lanzada, lanzar] = useState(null); // la aplicación que se acaba de abrir
  const [viaje, viajar] = useState(null); // mientras la llevas a otro sitio
  const [orden, ordenar] = useState(null); // mientras cambias una aplicación de sitio
  const [seguro, preguntar] = useState(false);
  const espera = useRef(0), tacto = useRef(null);
  const aqui = viaje ? { ...c, ...viaje } : c;
  const cosas = useMemo(() => orden ? orden.ids.map((id) => c.cosas.find((x) => x.id === id)).filter(Boolean) : c.cosas, [c.cosas, orden]);
  const huecos = cosas.length + (cae ? 1 : 0);
  const sinNada = !cosas.length && !cae;
  const p = plano(aqui, huecos, editando, listando, area);
  const estira = (retraso = 0) => quieto ? { duration: 0 } : abierta ? { ...FUERTE, delay: retraso } : RECOGE;
  const agarrada = viaje !== null;
  const baldosa = { x: aqui.x - (cae ? 5 : 0), y: aqui.y - (cae ? 5 : 0), width: LADO + (cae ? 10 : 0), height: LADO + (cae ? 10 : 0) };

  // La capa líquida mide lo justo, porque el filtro cuesta según lo grande que sea. Al cerrar espera a que acabe
  const caja = abierta ? { x: p.x - BORDE, y: p.y - BORDE, width: p.ancho + BORDE * 2, height: p.alto + BORDE * 2 } : { x: aqui.x - BORDE, y: aqui.y - BORDE, width: LADO + BORDE * 2, height: LADO + BORDE * 2 };
  const clave = `${caja.x},${caja.y},${caja.width},${caja.height}`;
  const [grande, agrandar] = useState(caja);
  useLayoutEffect(() => {
    const junta = (a, b) => {
      const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
      return { x, y, width: Math.max(a.x + a.width, b.x + b.width) - x, height: Math.max(a.y + a.height, b.y + b.height) - y };
    };
    agrandar((antes) => junta(antes, caja));
    const luego = setTimeout(() => agrandar(caja), 900);
    return () => clearTimeout(luego);
  }, [clave]);

  // Dónde es sólida: ahí los clics son suyos y fuera la atraviesan
  useLayoutEffect(() => {
    alMedir(c.id, abierta ? { x: p.x - 8, y: p.y - 8, ancho: p.ancho + 16, alto: p.alto + 16 } : { x: aqui.x, y: aqui.y, ancho: LADO, alto: LADO });
  }, [abierta, p.x, p.y, p.ancho, p.alto, aqui.x, aqui.y]);
  useEffect(() => () => alMedir(c.id, null), []);
  useEffect(() => { if (!abierta) { pasar(null); caer(false); preguntar(false); ordenar(null); } }, [abierta]);
  useEffect(() => {
    if (!seguro) return;
    const olvida = setTimeout(() => preguntar(false), 3000);
    return () => clearTimeout(olvida);
  }, [seguro]);

  const entrar = () => {
    clearTimeout(espera.current);
    if (!abierta && !agarrada) espera.current = setTimeout(() => poner(c.id, "abierta"), ABRE);
  };

  // Llevarla a otro sitio: al agarrarla se recoge, y vas con la baldosa en la mano
  const coger = (ev) => {
    if (ev.button !== 0 || ev.target.closest("button, input")) return;
    ev.currentTarget.setPointerCapture(ev.pointerId);
    tacto.current = { x: ev.clientX, y: ev.clientY, dx: ev.clientX - c.x, dy: ev.clientY - c.y, movida: false };
  };
  const llevar = (ev) => {
    const t = tacto.current;
    if (!t) return;
    if (!t.movida) {
      if (Math.hypot(ev.clientX - t.x, ev.clientY - t.y) < 6) return;
      t.movida = true;
      clearTimeout(espera.current);
      escritorio.agarrar(true);
      if (abierta) Object.assign(t, { dx: LADO / 2, dy: LADO / 2 });
      poner(c.id, null, true);
    }
    const tope = (v, max) => Math.min(Math.max(v, 0), max - LADO);
    viajar({ x: tope(ev.clientX - t.dx, area.ancho), y: tope(ev.clientY - t.dy, area.alto) });
  };
  const soltar = () => {
    const t = tacto.current;
    tacto.current = null;
    if (!t?.movida) return;
    escritorio.agarrar(false);
    const sitio = { x: Math.round(viaje.x / 12) * 12, y: Math.round(viaje.y / 12) * 12 };
    escritorio.cambiar(c.id, sitio);
    viajar(sitio);
    setTimeout(() => viajar(null), 400); // hasta que vuelva guardada
  };

  // Cambiar de sitio una aplicación, con la carpeta en edición
  const mover = (ev, id) => {
    if (!editando || ev.button !== 0 || ev.target.closest("button.fuera")) return;
    ev.currentTarget.setPointerCapture(ev.pointerId);
    ordenar({ id, ids: c.cosas.map((x) => x.id), dx: 0, dy: 0, desde: { x: ev.clientX, y: ev.clientY } });
  };
  const moviendo = (ev) => {
    if (!orden) return;
    const donde = { x: ev.clientX, y: ev.clientY };
    const a = cosas.findIndex((_, i) => dentroDe(donde, p.celda(i)));
    const ids = [...orden.ids], de = ids.indexOf(orden.id);
    if (a >= 0 && a !== de) ids.splice(a, 0, ...ids.splice(de, 1));
    ordenar({ ...orden, ids, donde });
  };
  const movida = () => {
    if (!orden) return;
    escritorio.cambiar(c.id, { orden: orden.ids });
    ordenar({ ...orden, donde: null });
    setTimeout(() => ordenar(null), 300);
  };

  const abrir = (cosa) => {
    if (editando || lanzada) return;
    escritorio.abrir(c.id, cosa.id);
    lanzar(cosa.id);
    setTimeout(() => { poner(c.id, null, true); lanzar(null); }, 260);
  };

  const soltarFicheros = {
    onDragEnter: (ev) => { ev.preventDefault(); clearTimeout(espera.current); caer(true); if (!abierta) poner(c.id, "abierta"); },
    onDragOver: (ev) => { ev.preventDefault(); ev.dataTransfer.dropEffect = "link"; },
    onDragLeave: (ev) => { if (!ev.currentTarget.contains(ev.relatedTarget)) caer(false); },
    onDrop: (ev) => { ev.preventDefault(); caer(false); if (ev.dataTransfer.files.length) escritorio.soltar(c.id, [...ev.dataTransfer.files]) /* la lista tal cual no pasa el puente */; },
  };

  const vacia = sinNada && !listando;
  const suelto = { x: p.x, y: p.arriba, width: p.ancho, height: ALTO };
  return (
    <div className={`carpeta ${abierta ? "abierta" : ""} ${aparte ? "aparte" : ""}`} style={{ "--tono": TONOS[c.tono] ?? TONOS.neutro, zIndex: abierta || agarrada ? 5 : 1 }} {...soltarFicheros}>
      <div className="capa" aria-hidden="true" style={{ left: grande.x, top: grande.y, width: grande.width, height: grande.height }}>
        <div style={{ transform: `translate(${-grande.x}px, ${-grande.y}px)` }}>
          {cosas.map((cosa, i) => {
            const casa = { x: aqui.x + 20, y: aqui.y + 20, width: LADO - 40, height: LADO - 40 };
            const sitio = abierta && !listando ? { ...p.celda(i) } : listando ? { x: p.x + p.ancho / 2 - 20, y: p.arriba + 30, width: 40, height: 40 } : casa;
            if (abierta && !listando && encima === cosa.id && !orden) Object.assign(sitio, { x: sitio.x - 4, y: sitio.y - 4, width: sitio.width + 8, height: sitio.height + 8 });
            if (orden?.id === cosa.id && orden.donde) Object.assign(sitio, { x: orden.donde.x - ANCHO / 2, y: orden.donde.y - ALTO / 2 });
            return <motion.i key={cosa.id} className="gota" initial={false} animate={sitio} transition={encima || orden ? { ...FUERTE, delay: 0 } : estira(0.02 + i * 0.016)} />;
          })}
          <motion.i className="gota" initial={false} animate={cae && abierta ? p.celda(cosas.length) : vacia && abierta ? suelto : listando ? p.lista : { x: aqui.x + 24, y: aqui.y + 24, width: LADO - 48, height: LADO - 48 }} transition={estira()} />
          <motion.i className="gota" initial={false} animate={editando ? p.pie : abierta ? { ...p.cabeza, x: p.cabeza.x + 20, width: p.cabeza.width - 40 } : { x: aqui.x + 24, y: aqui.y + 24, width: LADO - 48, height: LADO - 48 }} transition={estira(0.05)} />
          <motion.i className="gota cuerpo" initial={false} animate={abierta ? { ...p.cabeza, borderRadius: 18 } : { ...baldosa, borderRadius: 25 }} transition={agarrada && !quieto ? { type: "spring", stiffness: 900, damping: 50 } : estira()} />
        </div>
      </div>

      <div className="asa" onPointerEnter={entrar} onPointerLeave={() => clearTimeout(espera.current)} onPointerDown={coger} onPointerMove={llevar} onPointerUp={soltar} onPointerCancel={soltar}
        onContextMenu={(ev) => { ev.preventDefault(); poner(c.id, "editar"); }}
        style={abierta && !agarrada ? { left: p.cabeza.x, top: p.cabeza.y, width: p.cabeza.width, height: p.cabeza.height } : { left: aqui.x, top: aqui.y, width: LADO, height: LADO }}>
        <AnimatePresence>
          {abierta && (
            <motion.div key={listando ? "lista" : editando ? "editar" : "ver"} className="cabeza" initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: 0.18, delay: quieto ? 0 : 0.1 } }} exit={{ opacity: 0, transition: { duration: 0.07 } }}>
              {editando ? <Nombre c={c} hecho={() => poner(c.id, null)} /> : <b>{listando ? `Añadir a ${c.nombre}` : c.nombre}</b>}
              {!editando && !listando && <button onClick={() => poner(c.id, "lista")} aria-label="Añadir aplicaciones" title="Añadir aplicaciones"><Dibujo de="mas" /></button>}
              {!editando && !listando && <button onClick={() => poner(c.id, "editar")} aria-label="Cambiar la carpeta" title="Cambiar la carpeta"><Dibujo de="lapiz" /></button>}
              {(editando || listando) && <button className="listo" onClick={() => poner(c.id, listando ? "abierta" : null, true)} aria-label="Listo" title="Listo"><Dibujo de="hecho" /></button>}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {cosas.map((cosa, i) => {
        const celda = p.celda(i), va = orden?.id === cosa.id && orden.donde;
        const fuera = abierta && !listando;
        const chico = miniatura(aqui, i, cosas.length);
        const sitio = va ? { x: orden.donde.x - ICONO / 2, y: orden.donde.y - ALTO / 2 + 14 } : { x: celda.x + (ANCHO - ICONO) / 2, y: celda.y + 14 };
        const sale = lanzada === cosa.id ? { scale: 1.5, opacity: 0 } : { scale: encima === cosa.id ? 1.08 : 1, opacity: 1 };
        return (
          <div key={cosa.id}>
            <motion.span className="icono" initial={false}
              animate={fuera ? { ...sitio, ...sale } : listando ? { ...chico, opacity: 0 } : chico}
              transition={lanzada === cosa.id ? { duration: 0.24, ease: [0.23, 1, 0.32, 1] } : encima || orden ? FUERTE : agarrada ? { type: "spring", stiffness: 900, damping: 50 } : estira(0.02 + i * 0.016)}><Icono cosa={cosa} /></motion.span>
            <AnimatePresence>
              {fuera && (
                <motion.div className={`celda ${editando ? "cambia" : ""} ${va ? "va" : ""}`} role="button" tabIndex={-1} aria-label={`Abrir ${cosa.nombre}`} title={cosa.nombre}
                  style={va ? { left: orden.donde.x - ANCHO / 2, top: orden.donde.y - ALTO / 2, width: ANCHO, height: ALTO } : { left: celda.x, top: celda.y, width: ANCHO, height: ALTO }}
                  initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { duration: 0.18, delay: quieto ? 0 : 0.12 + i * 0.016 } }} exit={{ opacity: 0, transition: { duration: 0.06 } }}
                  onPointerEnter={() => pasar(cosa.id)} onPointerLeave={() => pasar((e) => (e === cosa.id ? null : e))} onClick={() => abrir(cosa)}
                  onPointerDown={(ev) => mover(ev, cosa.id)} onPointerMove={moviendo} onPointerUp={movida} onPointerCancel={movida} onContextMenu={(ev) => { ev.preventDefault(); poner(c.id, "editar"); }}>
                  <span className="nombre">{cosa.nombre}</span>
                  {editando && <button className="fuera" onClick={(ev) => { ev.stopPropagation(); escritorio.quitar(c.id, cosa.id); }} aria-label={`Quitar ${cosa.nombre}`} title="Quitar de la carpeta"><Dibujo de="quitar" /></button>}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        );
      })}

      <AnimatePresence>
        {vacia && abierta && (
          <motion.div key="vacia" className="vacia" style={{ left: suelto.x, top: suelto.y, width: suelto.width, height: suelto.height }} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.12 } }} exit={{ opacity: 0, transition: { duration: 0.07 } }}>
            <p>Arrastra aquí tus accesos directos</p>
            <button onClick={() => poner(c.id, "lista")}>Elegir de la lista</button>
          </motion.div>
        )}
        {cae && abierta && !listando && (
          <motion.div key="cae" className="cae" style={{ left: p.celda(cosas.length).x, top: p.celda(cosas.length).y, width: ANCHO, height: ALTO }} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}><Dibujo de="mas" />Suéltalo</motion.div>
        )}
        {listando && (
          <motion.div key="lista" className="lista" style={{ left: p.lista.x, top: p.lista.y, width: p.lista.width, height: p.lista.height }} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.12 } }} exit={{ opacity: 0, transition: { duration: 0.07 } }}>
            <Lista c={c} programas={programas} />
          </motion.div>
        )}
        {editando && (
          <motion.div key="pie" className="pie" style={{ left: p.pie.x, top: p.pie.y, width: p.pie.width, height: p.pie.height }} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: 0.14 } }} exit={{ opacity: 0, transition: { duration: 0.07 } }}>
            <div className="tonos" role="radiogroup" aria-label="Color">
              {Object.entries(TONOS).map(([t, color]) => <button key={t} role="radio" aria-checked={t === c.tono} aria-label={t} style={{ "--suyo": color }} onClick={() => escritorio.cambiar(c.id, { tono: t })} />)}
            </div>
            {pantallas > 1 && <button className="util" onClick={() => escritorio.otraPantalla(c.id)} aria-label="Llevarla a la otra pantalla" title="A la otra pantalla"><Dibujo de="pantallas" /></button>}
            <button className={`util ${seguro ? "seguro" : ""}`} onClick={() => (seguro ? escritorio.quitar(c.id) : preguntar(true))} aria-label={seguro ? "Pulsa otra vez para quitar la carpeta" : "Quitar la carpeta"} title={seguro ? "Pulsa otra vez: tus aplicaciones no se borran" : "Quitar la carpeta"}><Dibujo de={seguro ? "hecho" : "basura"} /></button>
          </motion.div>
        )}
      </AnimatePresence>

      <motion.span className="rotulo" initial={false} animate={{ opacity: abierta ? 0 : 1 }} transition={{ duration: abierta ? 0.08 : 0.2, delay: abierta ? 0 : 0.12 }} style={{ left: aqui.x + LADO / 2, top: aqui.y + LADO + 7 }}>{c.nombre}</motion.span>
      {!cosas.length && !abierta && <span className="sin" style={{ left: aqui.x, top: aqui.y, width: LADO, height: LADO }}><Dibujo de="mas" /></span>}
    </div>
  );
});

function Nombre({ c, hecho }) {
  const [texto, escribir] = useState(c.nombre);
  const campo = useRef(null), ultimo = useRef(texto);
  ultimo.current = texto;
  useEffect(() => {
    const luego = setTimeout(() => { campo.current?.focus(); campo.current?.select(); }, 60); // la ventana tarda un poco en poder escribir
    return () => { clearTimeout(luego); if (ultimo.current !== c.nombre) escritorio.cambiar(c.id, { nombre: ultimo.current }); };
  }, []);
  return <input ref={campo} value={texto} maxLength={40} spellCheck={false} aria-label="Nombre de la carpeta" onChange={(ev) => escribir(ev.target.value)} onKeyDown={(ev) => ev.key === "Enter" && hecho()} />;
}

const llano = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function Lista({ c, programas }) {
  const [busca, buscar] = useState("");
  const campo = useRef(null);
  useEffect(() => { const luego = setTimeout(() => campo.current?.focus(), 60); return () => clearTimeout(luego); }, []);
  const puestas = new Set(c.cosas.map((x) => x.app).filter(Boolean));
  const salen = programas?.filter((p) => llano(p.nombre).includes(llano(busca.trim())));
  return (
    <>
      <label className="busca"><Dibujo de="lupa" /><input ref={campo} value={busca} onChange={(ev) => buscar(ev.target.value)} placeholder="Buscar" spellCheck={false} aria-label="Buscar una aplicación" /></label>
      {!salen ? <span className="gotitas" role="status" aria-label="Buscando tus aplicaciones"><i /><i /><i /></span>
        : salen.length ? (
          <div className="rejilla">
            {salen.map((p) => (
              <button key={p.sitio} aria-pressed={puestas.has(p.sitio)} title={p.nombre} onClick={() => escritorio.app(c.id, p.sitio)}>
                <Icono cosa={p} /><span>{p.nombre}</span>{puestas.has(p.sitio) && <em><Dibujo de="hecho" /></em>}
              </button>
            ))}
          </div>
        ) : <p className="ninguna">No hay ninguna que se llame así</p>}
    </>
  );
}

function Escritorio() {
  const [todo, contar] = useState({ carpetas: [], pantallas: 1 });
  const [abierta, abrir] = useState(null); // { id, modo }
  const [programas, tener] = useState(null);
  const [area, medir] = useState({ ancho: innerWidth, alto: innerHeight });
  const zonas = useRef(new Map()), cierre = useRef(0), dentro = useRef(false), de = useRef(null);
  de.current = abierta;

  const recoger = useCallback(() => {
    clearTimeout(cierre.current);
    abrir(null);
  }, []);
  const poner = useCallback((id, modo, ya) => {
    clearTimeout(cierre.current);
    if (modo === null) return abrir((a) => (a?.id === id ? null : a));
    if (modo === "lista") escritorio.programas();
    abrir((a) => (a && a.id !== id && a.modo !== "abierta" && modo === "abierta" ? a : { id, modo }));
  }, []);
  const alMedir = useCallback((id, zona) => {
    zona ? zonas.current.set(id, zona) : zonas.current.delete(id);
    escritorio.zonas([...zonas.current.values()]);
  }, []);

  useEffect(() => {
    escritorio.alCambiar(contar);
    escritorio.alHaberProgramas(tener);
    escritorio.alHaberIcono((sitio, icono) => tener((t) => t?.map((p) => (p.sitio === sitio ? { ...p, icono } : p))));
    escritorio.alPasar((si) => {
      dentro.current = si;
      clearTimeout(cierre.current);
      if (!si) cierre.current = setTimeout(() => abrir((a) => (a?.modo === "abierta" ? null : a)), CIERRA);
    });
    escritorio.alAbrir((id, como) => {
      clearTimeout(cierre.current);
      abrir({ id, modo: como === "editar" ? "editar" : "abierta" });
      if (como !== "editar") cierre.current = setTimeout(() => dentro.current || recoger(), como);
    });
    const alMedirse = () => medir({ ancho: innerWidth, alto: innerHeight });
    const alTeclear = (ev) => ev.key === "Escape" && recoger();
    const alIrse = () => abrir((a) => (a && a.modo !== "abierta" ? null : a)); // un clic en otra ventana: se acabó de editar
    addEventListener("resize", alMedirse);
    addEventListener("keydown", alTeclear);
    addEventListener("blur", alIrse);
    escritorio.lista();
    return () => { removeEventListener("resize", alMedirse); removeEventListener("keydown", alTeclear); removeEventListener("blur", alIrse); };
  }, []);

  const escribe = abierta?.modo === "editar" || abierta?.modo === "lista";
  const antes = useRef(false);
  useEffect(() => {
    if (escribe !== antes.current) escritorio.teclado((antes.current = escribe));
  }, [escribe]);
  const habia = useRef(false);
  useEffect(() => {
    if (!abierta && habia.current) escritorio.recogida();
    habia.current = !!abierta;
  }, [abierta]);

  return todo.carpetas.map((c) => <Carpeta key={c.id} c={c} modo={abierta?.id === c.id ? abierta.modo : null} aparte={abierta !== null && abierta.id !== c.id} poner={poner} area={area} pantallas={todo.pantallas} programas={programas} alMedir={alMedir} />);
}

createRoot(document.getElementById("raiz")).render(<><Filtros /><Escritorio /></>);
