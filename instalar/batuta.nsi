; Instalador de Batuta. Lo usa empaquetar.py. Se instala solo para tu usuario, sin permisos de administrador.
Unicode true
!include "MUI2.nsh"

!define CLAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\Batuta"
; Con qué nombre y dibujo salen sus notificaciones
!define AVISOS "Software\Classes\AppUserModelId\Batuta"

Name "Batuta"
OutFile "salida\Instalar Batuta.exe"
InstallDir "$LOCALAPPDATA\Programs\Batuta"
RequestExecutionLevel user
; Con lzma ocupa 90 MB menos, pero crearlo lleva diez minutos
SetCompressor zlib
ShowInstDetails nevershow
ShowUninstDetails nevershow
BrandingText " "
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=0 "ProductName" "Batuta"
VIAddVersionKey /LANG=0 "FileDescription" "Instalador de Batuta"
VIAddVersionKey /LANG=0 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=0 "LegalCopyright" ""

!define MUI_ICON "salida\batuta.ico"
!define MUI_UNICON "salida\batuta.ico"
!define MUI_FINISHPAGE_TITLE "Batuta está lista"
!define MUI_FINISHPAGE_TEXT "Ábrela cuando quieras desde el menú Inicio o el escritorio. La isla aparece arriba, en el centro de la pantalla."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Batuta.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Abrir Batuta ahora"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Spanish"

; Si está abierta, se cierra: sus ficheros no se pueden cambiar mientras se usan.
; El motor se apaga solo en cuanto se va la ventana, y deja la cámara como estaba.
!macro CERRAR_BATUTA
  nsExec::Exec 'taskkill /F /IM Batuta.exe'
  Pop $0
  StrCmp $0 "0" 0 +2
  Sleep 3500
!macroend

Section
  !insertmacro CERRAR_BATUTA
  RMDir /r "$LOCALAPPDATA\Programs\Batuta"
  SetOutPath "$INSTDIR"
  File /r "salida\Batuta\*"
  WriteUninstaller "$INSTDIR\Desinstalar Batuta.exe"
  CreateShortCut "$SMPROGRAMS\Batuta.lnk" "$INSTDIR\Batuta.exe"
  CreateShortCut "$DESKTOP\Batuta.lnk" "$INSTDIR\Batuta.exe"
  WriteRegStr HKCU "${AVISOS}" "DisplayName" "Batuta"
  WriteRegStr HKCU "${AVISOS}" "IconUri" "$INSTDIR\resources\motor\codigo\web\batuta.png"
  WriteRegStr HKCU "${CLAVE}" "DisplayName" "Batuta"
  WriteRegStr HKCU "${CLAVE}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${CLAVE}" "Publisher" "Batuta"
  WriteRegStr HKCU "${CLAVE}" "DisplayIcon" "$INSTDIR\Batuta.exe"
  WriteRegStr HKCU "${CLAVE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CLAVE}" "UninstallString" '"$INSTDIR\Desinstalar Batuta.exe"'
  WriteRegStr HKCU "${CLAVE}" "QuietUninstallString" '"$INSTDIR\Desinstalar Batuta.exe" /S'
  WriteRegDWORD HKCU "${CLAVE}" "EstimatedSize" ${TAMANO}
  WriteRegDWORD HKCU "${CLAVE}" "NoModify" 1
  WriteRegDWORD HKCU "${CLAVE}" "NoRepair" 1
SectionEnd

; Tus ajustes (%APPDATA%\Batuta) no se tocan
Section "Uninstall"
  !insertmacro CERRAR_BATUTA
  SetOutPath "$TEMP"
  Delete "$SMPROGRAMS\Batuta.lnk"
  Delete "$DESKTOP\Batuta.lnk"
  RMDir /r "$LOCALAPPDATA\Programs\Batuta"
  DeleteRegKey HKCU "${CLAVE}"
  DeleteRegKey HKCU "${AVISOS}"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Batuta"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run" "Batuta"
SectionEnd
