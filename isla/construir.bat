@echo off
rem Vuelve a crear web\isla.js y web\carpetas.js despues de cambiar los .jsx
cd /d "%~dp0"
for %%f in (isla carpetas) do node_modules\@esbuild\win32-x64\esbuild.exe %%f.jsx --bundle --minify --jsx=automatic --define:process.env.NODE_ENV='production' --outfile=..\web\%%f.js
