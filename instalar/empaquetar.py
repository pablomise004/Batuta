"""Convierte Batuta en una aplicación de Windows con su instalador.

    .venv\\Scripts\\python.exe instalar\\empaquetar.py

Deja `instalar/salida/Instalar Batuta.exe`. Dentro va todo (Python, las librerías y la ventana
flotante), así que funciona sin instalar nada más. No descarga nada: usa lo que ya hay aquí.
"""

import compileall
import os
import py_compile
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import oido  # noqa: E402
from musica import construir  # noqa: E402

VERSION = "0.10.0"
AQUI = Path(__file__).parent
BATUTA = AQUI.parent
SALIDA = AQUI / "salida"
APP = SALIDA / "Batuta"
SOBRA_PYTHON = ("test", "idlelib", "ensurepip", "turtledemo", "site-packages", "__pycache__", "lib2to3", "venv")
SOBRA_LIBRERIAS = ("pip", "pip-*", "__pycache__", "_virtualenv*", "tests")
MAKENSIS = Path(os.environ["LOCALAPPDATA"]) / "electron-builder/Cache/nsis/nsis-3.0.4.1/Bin/makensis.exe"


def modulos_propios():
    """Todos los .py de Batuta menos las pruebas."""
    return [f for f in BATUTA.glob("*.py") if f.stem != "pruebas"]


def copiar(origen, destino, *sobra):
    shutil.copytree(origen, destino, ignore=shutil.ignore_patterns(*sobra), dirs_exist_ok=True)


def main():
    if APP.exists():
        shutil.rmtree(APP)
    APP.mkdir(parents=True)

    print("Ventana flotante")
    copiar(BATUTA / "isla/node_modules/electron/dist", APP, "default_app.asar", "locales", "electron.exe")
    (APP / "locales").mkdir()
    for idioma in ("es.pak", "en-US.pak"):
        shutil.copy2(BATUTA / "isla/node_modules/electron/dist/locales" / idioma, APP / "locales")
    shutil.copy2(BATUTA / "isla/node_modules/electron/dist/electron.exe", APP / "Batuta.exe")
    icono = SALIDA / "batuta.ico"
    subprocess.run([sys.executable, "-B", AQUI / "icono.py", icono], check=True)
    subprocess.run(["node", AQUI / "rotular.cjs", APP / "Batuta.exe", icono, VERSION], check=True)
    ventana = APP / "resources/app"
    ventana.mkdir(parents=True)
    for f in (*(BATUTA / "isla").glob("*.js"), BATUTA / "isla/bandeja.ico"):
        shutil.copy2(f, ventana)
    (ventana / "package.json").write_text(f'{{"name":"batuta","productName":"Batuta","version":"{VERSION}","main":"principal.js"}}')

    print("Python y librerías")
    motor, base = APP / "resources/motor", Path(sys.base_prefix)
    python = motor / "python"
    copiar(base / "Lib", python / "Lib", *SOBRA_PYTHON)
    copiar(base / "DLLs", python / "DLLs", "_test*", "__pycache__")
    copiar(base / "tcl", python / "tcl", "demos", "*.lib", "tzdata", "nmake")
    for f in ("python.exe", "python3.dll", "python313.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / f, python)
    copiar(BATUTA / ".venv/Lib/site-packages", python / "Lib/site-packages", *SOBRA_LIBRERIAS)
    # Con este fichero, Python solo mira aquí dentro y no en el resto del ordenador
    (python / "python313._pth").write_text("Lib\nDLLs\nLib\\site-packages\n..\\codigo\n")

    print("Batuta")
    codigo = motor / "codigo"
    codigo.mkdir()
    for f in modulos_propios():
        shutil.copy2(f, codigo)
    for carpeta in ("web", "modelos"):
        copiar(BATUTA / carpeta, codigo / carpeta)
    if not construir():
        sys.exit("No se ha podido compilar musica.exe")
    copiar(BATUTA / "musica", codigo / "musica", "*.cs", "*.bat")
    if not oido.construir():
        sys.exit("No se ha podido compilar oido.exe")
    copiar(BATUTA / "oido", codigo / "oido", "*.cs", "*.bat")
    modo = py_compile.PycInvalidationMode.UNCHECKED_HASH
    for carpeta in (python / "Lib", codigo):
        compileall.compile_dir(carpeta, quiet=2, workers=0, invalidation_mode=modo, stripdir=str(APP))

    tamano = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file())
    print(f"Instalador (dentro van {tamano / 2**20:.0f} MB)", flush=True)
    if "--sin-instalador" in sys.argv:
        return
    subprocess.run([MAKENSIS, "/V2", "/INPUTCHARSET", "UTF8", f"/DVERSION={VERSION}", f"/DTAMANO={tamano // 1024}", AQUI / "batuta.nsi"], check=True)
    shutil.rmtree(APP)  # ya va dentro del instalador
    final = SALIDA / "Instalar Batuta.exe"
    print(f"Listo: {final} ({final.stat().st_size / 2**20:.0f} MB)")


if __name__ == "__main__":
    main()
