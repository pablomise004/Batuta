@echo off
rem Compila musica.exe con el compilador que ya trae Windows
cd /d "%~dp0"
set F=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
set W=%WINDIR%\System32\WinMetadata
"%F%\csc.exe" /nologo /optimize /target:exe /platform:x64 /out:musica.exe /r:"%F%\System.Runtime.dll" /r:"%F%\System.Runtime.InteropServices.WindowsRuntime.dll" /r:"%W%\Windows.Foundation.winmd" /r:"%W%\Windows.Media.winmd" /r:"%W%\Windows.Storage.winmd" musica.cs
