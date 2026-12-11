@echo off
rem Installs what Voice Ops needs (setup\install.ps1): Python, its packages, and the squad's ears and voice, all in
rem runtime\ inside this folder. About 5 GB to download. Run it again to carry on if it stops.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup\install.ps1" %*
