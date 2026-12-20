@echo off
rem Compila oido.exe con el compilador que ya trae Windows
cd /d "%~dp0"
set F=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
"%F%\csc.exe" /nologo /optimize /target:exe /platform:x64 /out:oido.exe /r:"%F%\WPF\System.Speech.dll" oido.cs
