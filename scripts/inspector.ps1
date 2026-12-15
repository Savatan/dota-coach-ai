param(
    [switch]$Setup,
    [switch]$Test,
    [switch]$RenderVideo,
    [ValidateRange(1, 65535)][int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot '.venv/Scripts/python.exe'
$frontend = Join-Path $projectRoot 'frontend'
$previousGoCache = $env:GOCACHE
$previousRender = $env:DOTACOACH_RENDER

Push-Location -LiteralPath $projectRoot
try {
    if ($Setup) {
        if (!(Test-Path -LiteralPath $venvPython)) {
            if ($env:DOTACOACH_PYTHON) {
                & $env:DOTACOACH_PYTHON -m venv .venv
            } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
                py.exe -3 -m venv .venv
            } elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
                python.exe -m venv .venv
            } else {
                throw 'Install Python 3.11+ or set DOTACOACH_PYTHON to the full path of python.exe.'
            }
            if ($LASTEXITCODE -ne 0) { throw 'Could not create the virtual environment.' }
        }
        & $venvPython -m pip install -r backend/requirements-dev.txt
        if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
        Push-Location -LiteralPath $frontend
        try {
            npm.cmd ci --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
            npm.cmd run build
            if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
        } finally {
            Pop-Location
        }
    }
    if (!(Test-Path -LiteralPath $venvPython)) { throw 'Run scripts/inspector.ps1 -Setup first.' }
    if ($Test) {
        & $venvPython -m pytest -q tests
        exit $LASTEXITCODE
    }
    if (!(Test-Path -LiteralPath (Join-Path $frontend 'dist/index.html'))) {
        throw 'Frontend is not built. Run scripts/inspector.ps1 -Setup.'
    }
    if (!$env:GOCACHE) {
        $env:GOCACHE = Join-Path ([IO.Path]::GetTempPath()) 'dota-coach-ai-go-build'
    }
    if ($RenderVideo) {
        & $venvPython -c "import imageio_ffmpeg, websocket, PIL, winrt.windows.media.ocr"
        if ($LASTEXITCODE -ne 0) {
            & $venvPython -m pip install -r backend/requirements-render.txt
            if ($LASTEXITCODE -ne 0) { throw 'Replay Engine setup failed.' }
        }
        $env:DOTACOACH_RENDER = '1'
    }
    Write-Host "Replay Inspector  http://127.0.0.1:$Port/"
    & $venvPython -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
    exit $LASTEXITCODE
} finally {
    $env:GOCACHE = $previousGoCache
    $env:DOTACOACH_RENDER = $previousRender
    Pop-Location
}
