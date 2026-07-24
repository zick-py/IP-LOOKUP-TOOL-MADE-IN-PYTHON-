@echo off
cd /d "%~dp0"
pyinstaller --clean --distpath "." --workpath "source\build" "source\ip_lookup.spec"
