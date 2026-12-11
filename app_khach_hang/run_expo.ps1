$projectDir = Split-Path -Parent $PSScriptRoot
$drive = @("Z:", "Y:", "X:", "W:") | Where-Object { -not (Test-Path "$_\\") } | Select-Object -First 1

if (-not $drive) {
    Write-Error "Khong tim thay o dia ao trong de map duong dan."
    exit 1
}

subst $drive $projectDir
try {
    Push-Location "$drive\app_khach_hang"
    npx expo start @args
} finally {
    Pop-Location
    subst $drive /d | Out-Null
}
