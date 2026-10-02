@echo off
set "DOCKER_BIN=C:\Users\iago.bontempo\AppData\Local\Programs\DockerDesktop\resources\bin"
set "PATH=%DOCKER_BIN%;%PATH%"

echo ========================================================
echo   AgroClima 2.0 - Inicializador de Containers Docker
echo ========================================================

"%DOCKER_BIN%\docker.exe" compose up --build -d
echo.
echo Status dos servicos:
"%DOCKER_BIN%\docker.exe" ps
echo.
echo AgroClima no ar em: http://localhost:8000/docs
