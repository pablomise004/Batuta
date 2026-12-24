import { memo, useCallback, useEffect, useRef, useState } from "react";
import { Opciones } from "./liquido.jsx";

// ── Lo que eliges en la isla se guarda en su ventana ──

const DE_FABRICA = { vista: "mano", grande: false, datos: [], isla: "mini", musica: "spotify", enPausa: false };

export function useGustos() {
  const [gustos, poner] = useState(() => {
    try { return { ...DE_FABRICA, ...JSON.parse(localStorage.getItem("isla")) }; } catch { return DE_FABRICA; }
  });
  const cambiar = useCallback((nuevo) => poner((antes) => {
    const todo = { ...antes, ...(typeof nuevo === "function" ? nuevo(antes) : nuevo) };
    localStorage.setItem("isla", JSON.stringify(todo));
    return todo;
  }), []);
  return [gustos, cambiar];
}

// ── Datos en directo ──

const cifra = (n, d = 0) => n.toLocaleString("es-ES", { minimumFractionDigits: d, maximumFractionDigits: d });
const suya = (e) => e.manos?.find((m) => m.principal);

export const DATOS = {
  fotos: { nombre: "Fotos", valor: (e) => `${cifra(e.fps)} /s` },
  retraso: { nombre: "Retraso", valor: (e) => `${cifra(e.ms.total)} ms` },
  luz: { nombre: "Luz", valor: (e) => `${cifra((e.luz / 255) * 100)} %` },
  pinza: { nombre: "Pulgar a índice", valor: (e) => (suya(e) ? `${cifra(suya(e).pinzas.indice * 100)} %` : "–") },
  giro: { nombre: "Giro", valor: (e) => (suya(e) ? `${suya(e).giro}°` : "–") },
  cursor: { nombre: "Cursor", valor: (e) => e.cursor.join(", ") },
};

/** Los datos elegidos, refrescados unas 6 veces por segundo: más deprisa no se leen. */
export function Datos({ e, cuales }) {
  const visto = useRef({ t: 0, e });
  const ahora = performance.now();
  if (ahora - visto.current.t > 160) visto.current = { t: ahora, e };
  return (
    <dl className="datos">
      {Object.keys(DATOS).filter((d) => cuales.includes(d)).map((d) => (
        <div key={d}><dt>{DATOS[d].nombre}</dt><dd>{DATOS[d].valor(visto.current.e)}</dd></div>
      ))}
    </dl>
  );
}

// ── El panel ──

const Mini = ({ children }) => <svg className="mini" viewBox="0 0 40 24" aria-hidden="true"><rect x="1" y="1" width="38" height="22" rx="4" />{children}</svg>;
// Una mano abierta: cada dedo es un trazo gordo de punta redonda, y la palma los une
const DEDITOS = [
  ["pulgar", "M18.5 20.5 15.5 18 12.8 14.2"], ["indice", "M19.5 20.5 17.3 12.5 16.2 6.8"], ["corazon", "M20 20.5 19.9 12 19.8 4.6"],
  ["anular", "M20.5 20.5 22.5 12.4 23.3 5.8"], ["menique", "M21 20.5 24.8 13.6 26.5 9"],
];
const Silueta = () => (
  <g className="silueta">
    <path className="palma" d="M16.2 12.5h9.7c0 4-.7 6.3-2.3 8.200V23h-6v-2c-1.4-1.8-2-3.5-1.4-8.5z" />
    {DEDITOS.map(([d, trazo]) => <path key={d} d={trazo} />)}
  </g>
);
const Huesos = () => DEDITOS.map(([d, trazo]) => <path key={d} className="hueso" d={trazo} style={{ stroke: `var(--${d})` }} />);
const Paisaje = () => <path className="lleno" d="M1.8 17c4-5 7-5 10.5-1.500s8 1.5 12-2 8-4 13.9-1v7q0 2.7-2.7 2.7h-31q-2.7 0-2.7-2.7z" />;
const VISTAS = [
  { id: "camara", texto: "Cámara", dibujo: <Mini><Paisaje /><Silueta /><Huesos /></Mini> },
  { id: "tenue", texto: "Atenuada", dibujo: <Mini><g opacity="0.35"><Paisaje /><Silueta /></g><Huesos /></Mini> },
  { id: "mano", texto: "Dedos", dibujo: <Mini><Huesos /></Mini> },
  { id: "3d", texto: "Mano 3D", dibujo: <Mini><g className="piel"><Silueta /></g></Mini> },
  { id: "punto", texto: "Punto", dibujo: <Mini><circle className="lleno" cx="24" cy="10" r="3.5" /></Mini> },
];
const ISLAS = [{ id: "mini", texto: "Minimizada" }, { id: "entera", texto: "Entera" }];
const MUSICAS = [{ id: "spotify", texto: "Spotify" }, { id: "todo", texto: "Todo" }, { id: "nada", texto: "No" }];
const SENTIDOS = [{ id: false, texto: "Dedos arriba, sube" }, { id: true, texto: "Al revés" }];
const MANOS = [{ id: "derecha", texto: "Derecha" }, { id: "izquierda", texto: "Izquierda" }, { id: "las dos", texto: "Las dos" }];
const SI_O_NO = [{ id: true, texto: "Sí" }, { id: false, texto: "No" }];
const CONTESTA = [{ id: true, texto: "En alto" }, { id: false, texto: "Escrito" }];
const NO_OYE = { sin_micro: "No oigo ningún micrófono", sin_idioma: "A Windows le falta el reconocimiento de voz en español" };
const TAMANOS = [{ id: "chico", texto: "Pequeño" }, { id: "grande", texto: "Grande" }];

export const Ajustes = memo(function Ajustes({ gustos, cambiar, pantallas, Dibujo, alCerrar, porDentro, otraPantalla, salir, alReves, mano, ajustar, arranque, arrancar, voz, clave, gustosVoz, gustarVoz, ponerClave, alMovil, carpetas, mandarCarpetas }) {
  // Salir pide un segundo clic, para no cerrarla sin querer
  const [seguro, preguntar] = useState(0);
  useEffect(() => {
    if (!seguro) return;
    const espera = setTimeout(() => preguntar(0), 3000);
    return () => clearTimeout(espera);
  }, [seguro]);
  const pedirSalir = () => {
    if (!seguro) preguntar(performance.now());
    else if (performance.now() - seguro > 450) salir(); // un doble clic no vale
  };
  const alternar = (d) => cambiar(({ datos }) => ({ datos: datos.includes(d) ? datos.filter((x) => x !== d) : [...datos, d] }));
  return (
    <>
      <header>
        <h2>Ajustes</h2>
        <button className="volver" onClick={alCerrar} aria-label="Cerrar ajustes"><Dibujo de="cerrar" /></button>
      </header>
      <h3>Qué se ve en el recuadro</h3>
      <Opciones nombre="Qué se ve en el recuadro" opciones={VISTAS} valor={gustos.vista} alElegir={(vista) => cambiar({ vista })} />
      <div className="pareja">
        <div><h3>Tamaño</h3><Opciones nombre="Tamaño del recuadro" opciones={TAMANOS} valor={gustos.grande ? "grande" : "chico"} alElegir={(t) => cambiar({ grande: t === "grande" })} /></div>
        <div><h3>Verlo en pausa</h3><Opciones nombre="Ver el recuadro en pausa" opciones={SI_O_NO} valor={gustos.enPausa} alElegir={(enPausa) => cambiar({ enPausa })} /></div>
      </div>
      <div className="pareja">
        <div><h3>Cuando no la usas</h3><Opciones nombre="Cómo está la isla cuando no la usas" opciones={ISLAS} valor={gustos.isla} alElegir={(isla) => cambiar({ isla })} /></div>
        <div><h3>Enseñar la música</h3><Opciones nombre="Qué música se enseña" opciones={MUSICAS} valor={gustos.musica} alElegir={(musica) => cambiar({ musica })} /></div>
      </div>
      <h3>Datos en directo</h3>
      <div className="fichas">
        {Object.entries(DATOS).map(([d, { nombre }]) => (
          <button key={d} aria-pressed={gustos.datos.includes(d)} onClick={() => alternar(d)}><i />{nombre}</button>
        ))}
      </div>
      {clave ? (
        <div className="pareja">
          <div><h3>Escuchar «Oye Windows»</h3><Opciones nombre="Escuchar «Oye Windows»" opciones={SI_O_NO} valor={gustosVoz.si} alElegir={(si) => gustarVoz({ si })} /></div>
          <div><h3>Contestar</h3><Opciones nombre="Cómo contesta" opciones={CONTESTA} valor={gustosVoz.alto} alElegir={(alto) => gustarVoz({ alto })} /></div>
        </div>
      ) : (
        <div className="linea ancha"><h3>Hablar con Batuta</h3><button className="suelto" onClick={ponerClave}><Dibujo de="micro" />Poner la clave de Groq</button></div>
      )}
      {NO_OYE[voz] && <p className="pega">{NO_OYE[voz]}</p>}
      <div className="pareja">
        <div><h3>Mano que manda</h3><Opciones nombre="Mano que manda" opciones={MANOS} valor={mano} alElegir={(cual) => ajustar({ mano: cual })} /></div>
        <div><h3>Scroll</h3><Opciones nombre="Hacia dónde va el scroll" opciones={SENTIDOS} valor={alReves} alElegir={(si) => ajustar({ al_reves: si })} /></div>
      </div>
      {carpetas && (
        <div className="linea"><h3>Carpetas en el escritorio</h3>
          <div className="junto">
            {carpetas.cuantas > 0 && <Opciones nombre="Carpetas en el escritorio" opciones={SI_O_NO} valor={carpetas.si} alElegir={mandarCarpetas} />}
            <button className="suelto" onClick={() => { mandarCarpetas("nueva"); alCerrar(); }}><Dibujo de="carpeta" />Nueva</button>
          </div>
        </div>
      )}
      {arranque !== null && (
        <div className="linea"><h3>Arrancar con Windows</h3><Opciones nombre="Arrancar con Windows" opciones={SI_O_NO} valor={arranque} alElegir={arrancar} /></div>
      )}
      <div className="mas">
        <button onClick={porDentro}><Dibujo de="ojo" />Por dentro</button>
        <button onClick={alMovil}><Dibujo de="telefono" />Móvil</button>
        {pantallas > 1 && <button onClick={otraPantalla}><Dibujo de="pantallas" />Otra pantalla</button>}
        <button onClick={pedirSalir} className={seguro ? "seguro" : ""}><Dibujo de="salir" />{seguro ? "¿Salir?" : "Salir"}</button>
      </div>
    </>
  );
});
