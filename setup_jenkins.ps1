# Sets up Docker Desktop + Jenkins for the iot-dashboard project. Log: setup_log.txt
$ErrorActionPreference = "Continue"
$log = Join-Path $PSScriptRoot "setup_log.txt"
function Log($m) { $line = "$(Get-Date -Format HH:mm:ss) $m"; Write-Host $line; Add-Content -Path $log -Value $line }
Set-Content -Path $log -Value "=== setup started ==="

# 1. Find Docker Desktop
$candidates = @("C:\Program Files\Docker\Docker\Docker Desktop.exe",
                "$env:LOCALAPPDATA\Programs\Docker\Docker\Docker Desktop.exe",
                "$env:LOCALAPPDATA\Docker\Docker Desktop.exe")
$exe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $exe) {
    Log "Docker Desktop.exe not found in standard places, searching..."
    $found = Get-ChildItem "C:\Program Files","$env:LOCALAPPDATA","C:\ProgramData" -Filter "Docker Desktop.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { $exe = $found.FullName }
}
if (-not $exe) {
    Log "Docker Desktop is missing -> reinstalling with winget (approve the admin prompt if it appears)"
    winget uninstall -e --id Docker.DockerDesktop --silent 2>&1 | ForEach-Object { Log "  $_" }
    winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements 2>&1 | ForEach-Object { Log "  $_" }
    $exe = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $exe) { Log "RESULT: INSTALL_FAILED"; exit 1 }
    Log "Installed. A reboot is usually required before first start."
}
Log "Docker Desktop: $exe"

# 2. WSL status
Log "WSL status:"
$wslText = (wsl --status 2>&1 | Out-String) -replace [char]0, ""
foreach ($l in ($wslText -split "`r?`n")) { if ($l.Trim()) { Log ("  " + $l.Trim()) } }

# 3. Start Docker Desktop and wait for engine
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Log "Starting Docker Desktop..."
    Start-Process $exe
    $ok = $false
    for ($i = 1; $i -le 60; $i++) {
        Start-Sleep -Seconds 5
        docker info *> $null
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
        if ($i % 6 -eq 0) { Log "  waiting for Docker engine... $($i*5)s" }
    }
    if (-not $ok) { Log "RESULT: ENGINE_NOT_STARTED (look at the Docker Desktop window)"; exit 1 }
}
Log "Docker engine is running: $(docker version --format '{{.Server.Version}}')"

# 4. Jenkins container
$exists = docker ps -a --filter "name=^jenkins$" --format "{{.Names}}"
if ($exists -eq "jenkins") {
    Log "Jenkins container exists -> starting"
    docker start jenkins 2>&1 | ForEach-Object { Log "  $_" }
} else {
    Log "Creating Jenkins container (download may take a few minutes)..."
    docker run -d --name jenkins --restart unless-stopped -p 8080:8080 -v jenkins_home:/var/jenkins_home -v /var/run/docker.sock:/var/run/docker.sock --user root jenkins/jenkins:lts 2>&1 | ForEach-Object { Log "  $_" }
}

Log "Installing docker CLI and python3 inside Jenkins..."
docker exec jenkins sh -c "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io python3 python3-venv >/dev/null && docker --version && python3 --version" 2>&1 | ForEach-Object { Log "  $_" }

# 5. Admin password
$pw = $null
for ($i = 1; $i -le 30; $i++) {
    $pw = docker exec jenkins cat /var/jenkins_home/secrets/initialAdminPassword 2>$null
    if ($pw) { break }
    Start-Sleep -Seconds 3
}
if ($pw) {
    Set-Content -Path (Join-Path $PSScriptRoot "jenkins_password.txt") -Value $pw
    Log "Jenkins initial password saved to jenkins_password.txt"
} else { Log "Password file not found (Jenkins may already be configured)" }
Log "RESULT: OK -> open http://localhost:8080"
