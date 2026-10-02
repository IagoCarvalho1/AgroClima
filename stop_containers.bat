@echo off
set "DOCKER_BIN=C:\Users\iago.bontempo\AppData\Local\Programs\DockerDesktop\resources\bin"
set "PATH=%DOCKER_BIN%;%PATH%"

echo ========================================================
echo   AgroClima 2.0 - Parando Containers Docker
echo ========================================================

"%DOCKER_BIN%\docker.exe" compose down
