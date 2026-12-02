# One command from a fresh clone to a running Query Lab. Options: .\run.ps1 --help
# If scripts are blocked: powershell -ExecutionPolicy Bypass -File .\run.ps1
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$check = 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'
$candidates = @(
    @{ Exe = '.\.venv\Scripts\python.exe'; Pre = @() },
    @{ Exe = 'py'; Pre = @('-3.12') },
    @{ Exe = 'python'; Pre = @() },
    @{ Exe = 'python3'; Pre = @() }
)
foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
    $pre = $c.Pre
    & $c.Exe @pre -c $check 2>$null
    if ($LASTEXITCODE -eq 0) {
        & $c.Exe @pre scripts\lab.py @args
        exit $LASTEXITCODE
    }
}
Write-Error ("Python 3.12 was not found. Install it from https://www.python.org/downloads/ " +
             "(or: winget install Python.Python.3.12), then rerun .\run.ps1.")
exit 1
