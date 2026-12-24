// El diario de Batuta: cuándo arranca, cuándo se cierra y por qué. Se queda en este ordenador, en sucesos.txt,
// y también escribe en él el motor (registro.py). Se ve en «Por dentro».
const fs = require("node:fs");
const path = require("node:path");

const TOPE = 300_000; // bytes: pasado esto, se empieza otro y se guarda el anterior
const GUARDADOS = 6; // de los registros enteros del motor, los últimos

module.exports = function diario(datos) {
  const fichero = path.join(datos, "sucesos.txt");
  const marca = path.join(datos, "abierta.json"); // mientras está, Batuta sigue abierta o no se cerró bien
  const registros = path.join(datos, "registros");
  fs.mkdirSync(registros, { recursive: true });

  const dos = (n) => String(n).padStart(2, "0");
  const hora = (d = new Date()) => `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())} ${dos(d.getHours())}:${dos(d.getMinutes())}:${dos(d.getSeconds())}`;

  function anotar(texto, tipo = "nota") {
    try {
      if (fs.statSync(fichero, { throwIfNoEntry: false })?.size > TOPE) fs.renameSync(fichero, path.join(registros, "sucesos-anteriores.txt"));
      fs.appendFileSync(fichero, `${hora()}\t${tipo}\t${String(texto).replace(/\s+/g, " ").trim()}\n`);
    } catch {} // sin sitio en el disco, lo primero es que Batuta siga
  }

  /** Lo que ha dicho el motor esta vez. Los de antes se guardan: al caerse, el que importa es el anterior. */
  function registroNuevo() {
    const actual = path.join(datos, "registro.txt");
    try {
      if (fs.statSync(actual, { throwIfNoEntry: false })?.size) {
        fs.renameSync(actual, path.join(registros, `motor ${hora(fs.statSync(actual).mtime).replaceAll(":", "-")}.txt`));
        const viejos = fs.readdirSync(registros).filter((f) => f.startsWith("motor ")).sort().slice(0, -GUARDADOS);
        for (const f of viejos) fs.unlinkSync(path.join(registros, f));
      }
    } catch {}
    return actual;
  }

  const final = (actual) => {
    try { return fs.readFileSync(actual, "utf8").trim().split("\n").filter((l) => !/^(INFO|W0000|I0000)/.test(l)).slice(-4).join("\n"); } catch { return ""; }
  };

  return {
    anotar, registroNuevo, final, fichero,
    abrir(version) {
      let antes = null;
      try { antes = JSON.parse(fs.readFileSync(marca, "utf8")); } catch {}
      if (antes) anotar(`La vez anterior no se cerró bien: seguía abierta a las ${antes.visto}`, "fallo");
      anotar(`Se abre Batuta ${version}`, "abre");
      this.sigue();
    },
    sigue: () => fs.writeFile(marca, JSON.stringify({ visto: hora() }), () => {}),
    cerrar(motivo) {
      anotar(`Se cierra: ${motivo}`, "cierra");
      try { fs.unlinkSync(marca); } catch {}
    },
  };
};
