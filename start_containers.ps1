$dockerBin = "C:\Users\iago.bontempo\AppData\Local\Programs\DockerDesktop\resources\bin"
$env:Path = "$dockerBin;$env:Path"

Write-Host "Iniciando build e deploy dos containers..." -ForegroundColor Cyan
& "$dockerBin\docker.exe" compose up --build -d
Write-Host "Status dos containers:" -ForegroundColor Green
& "$dockerBin\docker.exe" ps
