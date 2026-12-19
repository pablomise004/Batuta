// Pone a Batuta.exe su icono y su nombre: node rotular.cjs <exe> <icono> <versión>
const fs = require("node:fs");
const path = require("node:path");
const { NtExecutable, NtExecutableResource, Data, Resource } = require(path.join(__dirname, "../isla/node_modules/resedit"));

const [exe, icono, version] = process.argv.slice(2);
const programa = NtExecutable.from(fs.readFileSync(exe), { ignoreCert: true });
const recursos = NtExecutableResource.from(programa);
const grupo = Resource.IconGroupEntry.fromEntries(recursos.entries)[0];
const dibujos = Data.IconFile.from(fs.readFileSync(icono)).icons.map((i) => i.data);
Resource.IconGroupEntry.replaceIconsForResource(recursos.entries, grupo.id, grupo.lang, dibujos);

const datos = Resource.VersionInfo.fromEntries(recursos.entries)[0];
const numeros = [...version.split(".").map(Number), 0];
datos.setFileVersion(...numeros);
datos.setProductVersion(...numeros);
for (const idioma of datos.getAllLanguagesForStringValues()) {
  datos.setStringValues(idioma, {
    ProductName: "Batuta", FileDescription: "Batuta", InternalName: "Batuta",
    OriginalFilename: "Batuta.exe", CompanyName: "Batuta", LegalCopyright: "",
  });
}
datos.outputToResourceEntries(recursos.entries);
recursos.outputResource(programa);
fs.writeFileSync(exe, Buffer.from(programa.generate()));
