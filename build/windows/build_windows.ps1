$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $repoRoot
try {
    python -m pytest -q
    if ($LASTEXITCODE -ne 0) {
        throw "pytest failed with exit code $LASTEXITCODE."
    }

    python build/make_icon.py
    if ($LASTEXITCODE -ne 0) {
        throw "Icon generation failed with exit code $LASTEXITCODE."
    }

    python -m PyInstaller --noconfirm --clean `
        --distpath (Join-Path $repoRoot 'dist') `
        --workpath (Join-Path $repoRoot 'build/pyinstaller/windows') `
        build/windows/RenameForge.spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }

    $compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if (-not $compiler) {
        $compilerPath = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6/ISCC.exe'
        if (Test-Path $compilerPath) {
            $compiler = $compilerPath
        }
    }
    if (-not $compiler) {
        throw 'Inno Setup 6 ISCC.exe is required and must be on PATH or in Program Files (x86).'
    }

    $compilerPath = if ($compiler.Source) { $compiler.Source } else { $compiler }
    & $compilerPath build/windows/installer.iss
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup compilation failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}