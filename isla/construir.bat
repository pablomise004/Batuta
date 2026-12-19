@echo off
rem Vuelve a crear web\isla.js despues de cambiar isla.jsx
cd /d "%~dp0"
node_modules\@esbuild\win32-x64\esbuild.exe isla.jsx --bundle --minify --jsx=automatic --define:process.env.NODE_ENV='production' --outfile=..\web\isla.js
