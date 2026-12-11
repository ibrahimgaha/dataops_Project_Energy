$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

$envPath = Join-Path $projectRoot ".env"
$examplePath = Join-Path $projectRoot ".env.example"
if (-not (Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath $examplePath -Destination $envPath
}

function New-RandomSecret {
    $bytes = New-Object byte[] 24
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $generator.GetBytes($bytes)
    $generator.Dispose()
    return [BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
}

$settings = [System.Collections.Generic.Dictionary[string, string]]::new()
$settings["MINIO_ROOT_USER"] = "energyflow_" + (New-RandomSecret).Substring(0, 12)
$settings["MINIO_ROOT_PASSWORD"] = New-RandomSecret
$settings["GRAFANA_ADMIN_USER"] = "energyflow_admin"
$settings["GRAFANA_ADMIN_PASSWORD"] = New-RandomSecret
$envText = [System.IO.File]::ReadAllText($envPath)
foreach ($key in $settings.Keys) {
    if ($envText -match "(?m)^$key=") {
        if ($envText -notmatch "(?m)^$key=.+$") {
            $envText = [regex]::Replace(
                $envText,
                "(?m)^$key=.*$",
                ($key + "=" + $settings[$key])
            )
        }
    } else {
        $envText += "`r`n" + $key + "=" + $settings[$key]
    }
}
[System.IO.File]::WriteAllText(
    $envPath,
    $envText,
    [System.Text.UTF8Encoding]::new($false)
)

New-Item -ItemType Directory -Force -Path (Join-Path $projectRoot "data\metabase") | Out-Null
docker compose up --build --detach
if ($LASTEXITCODE -ne 0) {
    throw "Docker Compose did not start. Check Docker Desktop and run docker compose logs."
}

Write-Host "EnergyFlow services started. Open Prefect at http://localhost:4200, Metabase at http://localhost:3000, Grafana at http://localhost:3001, and the S3 console at http://localhost:9001."
Write-Host "Generated local service passwords are stored only in the ignored .env file."
