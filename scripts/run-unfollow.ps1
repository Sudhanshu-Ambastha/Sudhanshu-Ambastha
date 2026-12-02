[CmdletBinding()]
param(
    [string]$EnvFile = ".env"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
$PythonScript = (Resolve-Path (Join-Path $RepoRoot ".github\scripts\unfollow.py")).Path

if (-not [System.IO.Path]::IsPathRooted($EnvFile)) {
    $EnvFile = Join-Path $RepoRoot $EnvFile
}

function Load-DotEnvIfMissing {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return
    }

    foreach ($rawLine in Get-Content -LiteralPath $Path -Encoding UTF8) {
        $line = $rawLine.Trim()

        if ([string]::IsNullOrWhiteSpace($line) -or $line.StartsWith("#")) {
            continue
        }

        if ($line.StartsWith("export ")) {
            $line = $line.Substring(7).Trim()
        }

        $eqIndex = $line.IndexOf("=")
        if ($eqIndex -le 0) {
            continue
        }

        $key = $line.Substring(0, $eqIndex).Trim()
        $value = $line.Substring($eqIndex + 1).Trim()

        if ($value.Length -ge 2) {
            if (($value.StartsWith('"') -and $value.EndsWith('"')) -or
                ($value.StartsWith("'") -and $value.EndsWith("'"))) {
                $value = $value.Substring(1, $value.Length - 2)
            }
        }

        $currentVal = [Environment]::GetEnvironmentVariable($key, "Process")
        if ([string]::IsNullOrEmpty($currentVal)) {
            [Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
}

Load-DotEnvIfMissing -Path $EnvFile

if ([string]::IsNullOrWhiteSpace($env:APP_ENV)) {
    $env:APP_ENV = "development"
}

if ([string]::IsNullOrWhiteSpace($env:GH_TOKEN)) {
    throw "GH_TOKEN is not set. Add GH_TOKEN=<key> to '$EnvFile' or set `$env:GH_TOKEN first."
}

# 4. Run the Python script
python $PythonScript