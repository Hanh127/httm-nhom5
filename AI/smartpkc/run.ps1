param(
    [string]$Config = "config.json",
    [string]$ListenAddress,
    [int]$Port,
    [string]$Cert,
    [string]$Key
)

$previousPythonPath = $env:PYTHONPATH
Push-Location -LiteralPath $PSScriptRoot
try {
    $pythonPaths = @((Join-Path $PSScriptRoot "src"))
    $ortPackages = Join-Path $PSScriptRoot "data\live-cuda-packages"
    $torchPackages = Join-Path $PSScriptRoot "data\training-gpu\Lib\site-packages"
    if ((Test-Path (Join-Path $ortPackages "onnxruntime")) -and (Test-Path (Join-Path $torchPackages "torch"))) {
        $pythonPaths += $ortPackages, $torchPackages
    }
    $env:PYTHONPATH = $pythonPaths -join [System.IO.Path]::PathSeparator
    $venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    $python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }
    $launchArguments = @("-m", "smartpkc", "--config", $Config)
    if ($ListenAddress) { $launchArguments += @("--host", $ListenAddress) }
    if ($Port) { $launchArguments += @("--port", $Port) }
    if ($Cert) { $launchArguments += @("--cert", $Cert) }
    if ($Key) { $launchArguments += @("--key", $Key) }
    & $python @launchArguments
    $exitCode = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $previousPythonPath
    Pop-Location
}
exit $exitCode
