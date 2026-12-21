$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectDir

Write-Host "PyRadGUI Web installer (Python $PythonVersion)" -ForegroundColor Cyan

$PythonVersion = $null
foreach ($Candidate in @("3.11", "3.10")) {
    try {
        & py "-$Candidate" --version | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $PythonVersion = $Candidate
            break
        }
    } catch { }
}

if (-not $PythonVersion) {
    Write-Host "Python 3.10 or 3.11 (64-bit) is required for this alpha installer." -ForegroundColor Red
    Write-Host "Install Python 3.11 from https://www.python.org/downloads/ and enable the Python Launcher."
    exit 1
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & py "-$PythonVersion" -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment." }
}

$Py = Join-Path $ProjectDir ".venv\Scripts\python.exe"
& $Py -m pip install --upgrade pip setuptools wheel
if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip build tools." }

# PyRadiomics 3.0.1 imports NumPy during its source build. Install its build
# prerequisites first and disable isolation for this dependency only.
& $Py -m pip install "numpy>=1.24,<2" Cython
if ($LASTEXITCODE -ne 0) { throw "Could not install NumPy/Cython build prerequisites." }

& $Py -m pip install --no-build-isolation "pyradiomics==3.0.1"
if ($LASTEXITCODE -ne 0) {
    Write-Host "PyRadiomics did not build. On Windows, install Visual Studio Build Tools with the Desktop development with C++ workload, then rerun this script." -ForegroundColor Red
    throw "PyRadiomics installation failed."
}

# Installing the local project now installs the remaining runtime dependencies.
& $Py -m pip install --no-build-isolation -e .
if ($LASTEXITCODE -ne 0) { throw "PyRadGUI Web installation failed." }

& $Py -m compileall -q pyradgui_web
if ($LASTEXITCODE -ne 0) { throw "Python source compilation failed." }

Write-Host "Installation completed. Run .\run_pyradgui.bat" -ForegroundColor Green
