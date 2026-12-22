$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$previousConfig = $env:PILLDJ_CONFIG

function Invoke-NativeEvidence([string]$mode, [string]$stem) {
    $process = Start-Process -FilePath "$projectRoot\dist\PILLDJ.exe" `
        -ArgumentList @($mode, "verification/$stem.json") `
        -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$PSScriptRoot/$stem.stdout.log" `
        -RedirectStandardError "$PSScriptRoot/$stem.stderr.log"
    $process.WaitForExit()
    $process.Refresh()
    if ($process.ExitCode -ne 0) { throw "$stem exit=$($process.ExitCode)" }
    $report = Get-Content -LiteralPath "$PSScriptRoot/$stem.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $report.passed) { throw "$stem runtime failed: $($report.errors)" }
    Write-Output "$stem passed"
}

try {
    $env:PILLDJ_CONFIG = "$PSScriptRoot/cues-verify-config.json"
    foreach ($stem in @('cues-exe-first', 'cues-exe-restart')) {
        foreach ($deck in @('A', 'B')) {
            Copy-Item -LiteralPath "$PSScriptRoot/cues-python_$deck.wav" -Destination "$PSScriptRoot/$($stem)_$deck.wav"
        }
    }
    Invoke-NativeEvidence '--verify-fx' 'cues-exe-first'
    Invoke-NativeEvidence '--verify-fx' 'cues-exe-restart'
    $env:PILLDJ_CONFIG = "$PSScriptRoot/cues-stems-config.json"
    Invoke-NativeEvidence '--verify-stems' 'cues-stems'
    $identity = [System.Diagnostics.FileVersionInfo]::GetVersionInfo("$projectRoot\dist\PILLDJ.exe")
    $identity | Select-Object ProductName,FileDescription,OriginalFilename,FileVersion |
        ConvertTo-Json | Set-Content -LiteralPath "$PSScriptRoot/hotcues-windows-identity.json" -Encoding UTF8
    & "$projectRoot\venv\Scripts\python.exe" "$PSScriptRoot/compare_hotcues.py"
    if ($LASTEXITCODE -ne 0) { throw 'Comparison failed' }
} finally {
    if ($null -eq $previousConfig) {
        Remove-Item -LiteralPath 'Env:PILLDJ_CONFIG' -ErrorAction SilentlyContinue
    } else {
        $env:PILLDJ_CONFIG = $previousConfig
    }
}
