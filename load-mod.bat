@echo off
setlocal
cd /d "%~dp0"

if exist "GemPiles-1.0.0.zip" del "GemPiles-1.0.0.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'modinfo.json','modicon.png','assets' -DestinationPath 'GemPiles-1.0.0.zip' -Force"
copy /Y "GemPiles-1.0.0.zip" "%AppData%\VintagestoryData\Mods\"