@echo off
rem Starts Voice Ops and opens its window (launch.ps1), with the latest version from GitHub. Closing the window stops
rem the game about 15 seconds later. ("& exit /b": an update may replace this file while it runs.)
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0launch.ps1" & exit /b
