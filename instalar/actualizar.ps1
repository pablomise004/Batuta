# Pasa los cambios de esta carpeta a la aplicacion ya instalada, sin crear el instalador otra vez.
# No sirve si cambian las librerias de Python o la version de Electron: entonces, empaquetar.py.
$ErrorActionPreference = 'Stop'
$batuta = Split-Path $PSScriptRoot -Parent
$app = Join-Path $env:LOCALAPPDATA 'Programs\Batuta\resources'
$codigo = Join-Path $app 'motor\codigo'
if (-not (Test-Path $codigo)) { throw 'Batuta no esta instalada: abre antes instalar\salida\Instalar Batuta.exe' }
# Los ayudantes de la musica y del oido no se pueden cambiar mientras funcionan: solo se tocan si son distintos
foreach ($cual in 'musica', 'oido') {
  $nuevo = "$batuta\$cual\$cual.exe"
  if (-not (Test-Path $nuevo)) { & "$batuta\$cual\construir.bat" }
  $puesto = "$codigo\$cual\$cual.exe"
  if (-not (Test-Path $puesto) -or (Get-FileHash $nuevo).Hash -ne (Get-FileHash $puesto).Hash) {
    New-Item -ItemType Directory -Force "$codigo\$cual" | Out-Null
    try { Copy-Item $nuevo $puesto -Force } catch { throw 'Cierra Batuta y repite: ha cambiado una parte que esta en uso' }
  }
}
# Las librerias que no estaban en las primeras versiones: las de la voz y las del movil (cifrado y codigo QR)
foreach ($libreria in 'edge_tts', 'tabulate', 'typing_extensions.py', 'cryptography', 'cffi', '_cffi_backend.cp313-win_amd64.pyd', 'pycparser', 'segno') {
  $origen = "$batuta\.venv\Lib\site-packages\$libreria"
  # Solo las que faltan: las que ya estan pueden estar en uso
  $destino = "$app\motor\python\Lib\site-packages\$libreria"
  if ((Test-Path $origen) -and -not (Test-Path $destino)) { Copy-Item $origen "$app\motor\python\Lib\site-packages" -Recurse -Force }
}
Copy-Item "$batuta\*.py" $codigo -Exclude pruebas.py
Copy-Item "$batuta\web\*" "$codigo\web" -Recurse -Force
Copy-Item "$batuta\modelos\*" "$codigo\modelos" -Force
Copy-Item "$batuta\isla\*.js", "$batuta\isla\bandeja.ico" "$app\app"
$version = [regex]::Match((Get-Content "$PSScriptRoot\empaquetar.py" -Raw), 'VERSION = "([\d.]+)"').Groups[1].Value
Set-Content "$app\app\package.json" "{`"name`":`"batuta`",`"productName`":`"Batuta`",`"version`":`"$version`",`"main`":`"principal.js`"}" -NoNewline
# El icono va dentro de Batuta.exe: solo se toca si ha cambiado, y con Batuta cerrada
$icono = "$PSScriptRoot\salida\batuta.ico"
$sello = "$app\batuta.ico"
New-Item -ItemType Directory -Force (Split-Path $icono) | Out-Null
& "$batuta\.venv\Scripts\python.exe" -B "$PSScriptRoot\icono.py" $icono
if (-not (Test-Path $sello) -or (Get-FileHash $icono).Hash -ne (Get-FileHash $sello).Hash) {
  $exe = Join-Path (Split-Path $app -Parent) 'Batuta.exe'
  if (Get-Process Batuta -ErrorAction SilentlyContinue) { 'El icono no se ha cambiado: cierra Batuta y repite' }
  else {
    Copy-Item $exe "$exe.nuevo" -Force
    & node "$PSScriptRoot\rotular.cjs" "$exe.nuevo" $icono $version
    if ($LASTEXITCODE -ne 0) { Remove-Item "$exe.nuevo"; throw 'No se ha podido poner el icono' }
    Move-Item "$exe.nuevo" $exe -Force
    Copy-Item $icono $sello -Force
    & ie4uinit.exe -show # que Windows vuelva a mirar los iconos
    'Icono cambiado'
  }
}
# Con que nombre y dibujo salen sus notificaciones (igual que en batuta.nsi)
$avisos = 'HKCU:\Software\Classes\AppUserModelId\Batuta'
New-Item $avisos -Force | Out-Null
Set-ItemProperty $avisos DisplayName 'Batuta'
Set-ItemProperty $avisos IconUri "$codigo\web\batuta.png"
# Lo ya compilado no mira si el codigo ha cambiado: hay que quitarlo
if (Test-Path "$codigo\__pycache__") { Remove-Item "$codigo\__pycache__" -Recurse -Force }
$iguales = (Get-FileHash "$batuta\web\isla.js").Hash -eq (Get-FileHash "$codigo\web\isla.js").Hash
"Actualizada: $iguales. Si Batuta esta abierta, cierrala y vuelve a abrirla."
