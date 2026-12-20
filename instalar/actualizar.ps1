# Pasa los cambios de esta carpeta a la aplicacion ya instalada, sin crear el instalador otra vez.
# No sirve si cambian las librerias de Python o la version de Electron: entonces, empaquetar.py.
$ErrorActionPreference = 'Stop'
$batuta = Split-Path $PSScriptRoot -Parent
$app = Join-Path $env:LOCALAPPDATA 'Programs\Batuta\resources'
$codigo = Join-Path $app 'motor\codigo'
if (-not (Test-Path $codigo)) { throw 'Batuta no esta instalada: abre antes instalar\salida\Instalar Batuta.exe' }
# El ayudante de la musica no se puede cambiar mientras funciona: solo se toca si es distinto
$musica = "$batuta\musica\musica.exe"
if (-not (Test-Path $musica)) { & "$batuta\musica\construir.bat" }
$puesta = "$codigo\musica\musica.exe"
if (-not (Test-Path $puesta) -or (Get-FileHash $musica).Hash -ne (Get-FileHash $puesta).Hash) {
  New-Item -ItemType Directory -Force "$codigo\musica" | Out-Null
  try { Copy-Item $musica $puesta -Force } catch { throw 'Cierra Batuta y repite: ha cambiado una parte que esta en uso' }
}
Copy-Item "$batuta\*.py" $codigo -Exclude pruebas.py
Copy-Item "$batuta\web\*" "$codigo\web" -Recurse -Force
Copy-Item "$batuta\modelos\*" "$codigo\modelos" -Force
Copy-Item "$batuta\isla\principal.js", "$batuta\isla\puente.js", "$batuta\isla\bandeja.ico" "$app\app"
# Con que nombre y dibujo salen sus notificaciones (igual que en batuta.nsi)
$avisos = 'HKCU:\Software\Classes\AppUserModelId\Batuta'
New-Item $avisos -Force | Out-Null
Set-ItemProperty $avisos DisplayName 'Batuta'
Set-ItemProperty $avisos IconUri "$codigo\web\batuta.png"
# Lo ya compilado no mira si el codigo ha cambiado: hay que quitarlo
if (Test-Path "$codigo\__pycache__") { Remove-Item "$codigo\__pycache__" -Recurse -Force }
$iguales = (Get-FileHash "$batuta\web\isla.js").Hash -eq (Get-FileHash "$codigo\web\isla.js").Hash
"Actualizada: $iguales. Si Batuta esta abierta, cierrala y vuelve a abrirla."
