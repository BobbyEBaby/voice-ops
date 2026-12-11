@echo off
rem Stops Voice Maze if it is stuck (it normally stops by itself after its window closes): whatever listens on port 8330.
for /f "tokens=5" %%p in ('netstat -ano -p tcp ^| findstr /r /c:":8330 .*LISTENING"') do (
    taskkill /PID %%p /F >nul 2>&1 && echo Stopped Voice Maze ^(PID %%p^).
)
