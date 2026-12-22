"use strict";

// De lo que ha pasado en la prueba guiada, saca los números y los consejos. Sin tocar la página, para poder probarlo solo.

const mitad = (lista) => { const o = [...lista].sort((a, b) => a - b); return o.length ? o[o.length >> 1] : null; };
const NOMBRES = { izquierdo: "clic", doble: "doble clic", derecho: "clic derecho", rueda: "clic de rueda", arrastre: "arrastrar", scroll: "scroll", volumen: "volumen" };
const CLICS = ["izquierdo", "doble", "derecho", "rueda", "arrastre"];

/**
 * `d`: { pasos: [{ que, bien, segundos }], falsos: [{ que, paso }], confundidos: [{ pedia, hizo }],
 *        muestras: [{ x, y, palma, ancha, abajo, arriba, izquierda, derecha }], perdidas: { abajo, arriba, izquierda, derecha, medio },
 *        luz: [], fps: [], cara: [], saltos, pasadas, ajustes: { firmeza, scroll } }
 */
function hacerInforme(d) {
  const falsos = d.falsos.filter((f) => CLICS.includes(f.que)).length;
  const aciertos = d.pasos.filter((p) => p.bien).length;
  const perdidas = Object.values(d.perdidas).reduce((s, n) => s + n, 0);
  const porGesto = {};
  for (const p of d.pasos) {
    const g = (porGesto[p.que] ??= { bien: 0, de: 0, segundos: [] });
    g.de++;
    if (p.bien) { g.bien++; g.segundos.push(p.segundos); }
  }
  const consejos = [];
  const decir = (texto, ajuste) => consejos.push(ajuste ? { texto, ajuste } : { texto });
  const n = d.muestras.length || 1;
  const parte = (lado) => d.muestras.filter((m) => m[lado]).length / n;
  const [x, y, palma, ancha, luz, fps, cara] = [...["x", "y", "palma", "ancha"].map((k) => mitad(d.muestras.map((m) => m[k]))), mitad(d.luz), mitad(d.fps), mitad(d.cara)];

  // La cámara. La imagen va en espejo: su derecha es la tuya
  const sale = (lado) => d.perdidas[lado] >= 2 || parte(lado) > 0.12;
  if (d.muestras.length > 60) {
    if (sale("abajo") || y > 0.74) decir("La cámara mira demasiado hacia arriba: la mano se te sale por abajo. Inclínala un poco hacia abajo, o trabaja con la mano más alta.");
    else if (sale("arriba") || y < 0.3) decir("La cámara mira demasiado hacia abajo: la mano se te sale por arriba. Inclínala un poco hacia arriba.");
    if (sale("derecha") || x > 0.8) decir("La mano se te sale por la derecha. Gira la cámara un poco hacia tu derecha, o muévete tú hacia la izquierda.");
    else if (sale("izquierda") || x < 0.25) decir("La mano se te sale por la izquierda. Gira la cámara un poco hacia tu izquierda, o muévete tú hacia la derecha.");
    if (palma > 0.4) decir("Tienes la mano muy cerca de la cámara, y así se sale enseguida. Aléjala un palmo.");
    else if (palma < 0.13) decir("La mano se ve muy pequeña. Acércate, o acerca la cámara.");
    if (ancha < 0.42) decir("La cámara te ve la mano de canto. Ponla más de frente: que la palma mire a la cámara.");
  }
  if (d.cara.length > 60 && Math.abs(cara - 0.5) > 0.3) decir(`Estás muy a un lado de la cámara. Gírala hacia tu ${cara > 0.5 ? "derecha" : "izquierda"} hasta quedar casi en el centro.`);
  if (luz !== null && luz < 60) decir("Hay poca luz, y a oscuras se inventa más cosas. Una lámpara delante de ti ayuda mucho.");
  if (fps !== null && fps < 20) decir("La cámara va lenta. Con más luz suele ir más deprisa.");
  if (d.perdidas.medio >= 3 && !(luz < 60)) decir("La mano se pierde a veces en mitad de la imagen. Suele ser por moverla muy deprisa o por un fondo parecido a la piel.");

  // Los ajustes que se pueden tocar para lo que ha fallado
  const { firmeza, scroll } = d.ajustes;
  const sinVer = ["izquierdo", "doble", "derecho", "rueda"].reduce((s, q) => s + (porGesto[q] ? porGesto[q].de - porGesto[q].bien : 0), 0);
  const redondo = (v) => Math.round(v * 100) / 100;
  if (falsos >= 3 && firmeza < 1) decir("Te salen clics sin querer. Con más firmeza hay que juntar más los dedos para que cuente.", { firmeza: redondo(Math.min(firmeza + 0.15, 1)) });
  else if (falsos <= 1 && sinVer >= 3 && firmeza > 0) decir("Le cuesta ver tus clics. Con menos firmeza basta con acercar los dedos.", { firmeza: redondo(Math.max(firmeza - 0.15, 0)) });
  if (d.pasadas >= 2 && scroll > 0.3) decir("Con el scroll te pasas de largo. Un poco más lento será más fácil parar.", { scroll: redondo(Math.max(scroll * 0.75, 0.3)) });
  if (!consejos.length) decir("La cámara está bien puesta y no hay nada que tocar.");

  return {
    resumen: { falsos, otros: d.falsos.length - falsos, confundidos: d.confundidos.length, aciertos, de: d.pasos.length, perdidas, saltos: d.saltos },
    porGesto: Object.fromEntries(Object.entries(porGesto).map(([q, g]) => [q, { bien: g.bien, de: g.de, segundos: g.segundos.length ? redondo(mitad(g.segundos)) : null }])),
    consejos,
    camara: { x, y, palma, ancha, luz, fps, cara, bordes: Object.fromEntries(["abajo", "arriba", "izquierda", "derecha"].map((l) => [l, redondo(parte(l))])) },
    perdidas: d.perdidas, pasadas: d.pasadas, falsos: d.falsos, confundidos: d.confundidos, pasos: d.pasos, ajustes: d.ajustes,
  };
}

if (typeof module !== "undefined") module.exports = { hacerInforme };
