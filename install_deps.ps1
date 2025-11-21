<#
install_deps.ps1
Creates a virtual environment and installs requirements. If faiss-cpu fails on Windows,
the script will inform you and attempt to install hnswlib as a fallback.

Run in PowerShell from project root:
  .\install_deps.ps1
#>

$venvPath = Join-Path $PSScriptRoot '.venv'
if (-Not (Test-Path $venvPath)) {
    Write-Host "Creating virtual environment at $venvPath ..."
    python -m venv $venvPath
} else {
    Write-Host "Virtual environment already exists at $venvPath"
}

Write-Host "Activating virtual environment..."
. "$venvPath\Scripts\Activate.ps1"

Write-Host "Upgrading pip..."
python -m pip install --upgrade pip

Write-Host "Installing packages from requirements.txt..."
$req = Join-Path $PSScriptRoot 'requirements.txt'
if (-Not (Test-Path $req)) {
    Write-Error "requirements.txt not found at $req"
    exit 1
}

$install = python -m pip install -r $req 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "Initial install failed. Inspecting error for faiss..."
    Write-Host $install
    if ($install -match 'faiss' -or $install -match 'faiss_cpu' -or $install -match 'faiss-cpu') {
        Write-Host "faiss installation failed. On Windows, faiss-cpu is often hard to install."
        Write-Host "Trying to install hnswlib as a fallback (lighter, approximate ANN)..."
        python -m pip install hnswlib
        if ($LASTEXITCODE -ne 0) {
            Write-Error "hnswlib install also failed. Please check error output above and consider using WSL or a Linux environment to install faiss."
            exit 1
        } else {
            Write-Host "hnswlib installed successfully. You can run the app; it will use hnswlib instead of faiss."
            exit 0
        }
    } else {
        Write-Error "Dependency installation failed. See output above."
        exit 1
    }
} else {
    Write-Host "All packages installed successfully."
}

Write-Host "Done. To run the app:"
Write-Host ". .\ .venv\Scripts\Activate.ps1; streamlit run .\app.py"
