[CmdletBinding()]
param(
    [string]$Overlay = 'eks',
    [string]$ReportDirectory,
    [string]$ExpectedImage,
    [string]$ToolsDirectory,
    [string]$WslDistribution = 'Ubuntu'
)
$ErrorActionPreference = 'Stop'
$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$overlayPath = [IO.Path]::GetFullPath((Join-Path $repoRoot "overlays/$Overlay"))
if (-not (Test-Path -LiteralPath (Join-Path $overlayPath 'kustomization.yaml'))) { throw "Overlay not found: $Overlay" }
if (-not $ReportDirectory) { $ReportDirectory = Join-Path $repoRoot ".reports/$Overlay" }
$ReportDirectory = [IO.Path]::GetFullPath($ReportDirectory)
$scriptPath = Join-Path $PSScriptRoot 'validate-overlay.sh'
$arguments = @()
if ($ExpectedImage) { $arguments += @('--expected-image', $ExpectedImage) }
if ($env:OS -eq 'Windows_NT') {
    function Convert-WslPath([string]$Value) {
        $converted = & wsl.exe -d $WslDistribution --exec wslpath -a -u $Value
        if ($LASTEXITCODE -ne 0) { throw "Cannot convert path for WSL: $Value" }
        ($converted -join "`n").Trim()
    }
    $scriptPath = Convert-WslPath $scriptPath
    $arguments += @((Convert-WslPath $overlayPath), (Convert-WslPath $ReportDirectory))
    if ($ToolsDirectory) {
        $linuxTools = Convert-WslPath ([IO.Path]::GetFullPath($ToolsDirectory))
        $linuxPath = (& wsl.exe -d $WslDistribution --exec printenv PATH) -join "`n"
        & wsl.exe -d $WslDistribution --exec env "PATH=${linuxTools}/venv/bin:${linuxTools}:$linuxPath" bash $scriptPath @arguments
    } else {
        & wsl.exe -d $WslDistribution --exec bash $scriptPath @arguments
    }
} else {
    if ($ToolsDirectory) { $env:PATH = "${ToolsDirectory}/venv/bin:${ToolsDirectory}:$env:PATH" }
    $arguments += @($overlayPath, $ReportDirectory)
    & bash $scriptPath @arguments
}
if ($LASTEXITCODE -ne 0) { throw "Overlay validation failed: $Overlay (exit $LASTEXITCODE). Reports: $ReportDirectory" }
