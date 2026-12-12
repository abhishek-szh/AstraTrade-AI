param([ValidateSet('web','api','paper','test','research','bench')][string]$Task = 'api')
Set-Location (Split-Path $PSScriptRoot -Parent)
$python = if (Test-Path .venv/Scripts/python.exe) { '.venv/Scripts/python.exe' } else { 'python' }
switch ($Task) {
  'web' { npm.cmd --prefix apps/web ci; if ($LASTEXITCODE -eq 0) { npm.cmd --prefix apps/web run build } }
  'api' {
    if (!(Test-Path apps/web/dist/index.html)) {
      npm.cmd --prefix apps/web ci
      if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
      npm.cmd --prefix apps/web run build
      if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    if (!$env:ASTRA_PASSWORD) {
      $securePassword = Read-Host 'Set an AstraTrade password (12+ characters)' -AsSecureString
      $env:ASTRA_PASSWORD = [System.Net.NetworkCredential]::new('', $securePassword).Password
    }
    if ($env:ASTRA_PASSWORD.Length -lt 12) {
      Write-Error 'AstraTrade password must have at least 12 characters.'
      exit 1
    }
    & $python -m uvicorn services.api.app:app --host 127.0.0.1 --port 8766
  }
  'paper' { & $python -m services.trading_engine.runner }
  'test' { & $python -m pytest }
  'research' { & $python -m astra research }
  'bench' { & $python -m astra bench }
}
exit $LASTEXITCODE

