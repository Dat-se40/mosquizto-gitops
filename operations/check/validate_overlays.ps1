param(
    [string]$Overlay = "local"
)
$overlayPath = ".\overlays\$Overlay"
Write-Host "Starting checking workflow"
# Step 1
Write-Host "Step 1: check existing overlay/$Overlay " -ForegroundColor Yellow
if (Test-Path (Join-Path $overlayPath "kustomization.yaml") ) {
    Write-Host "Config found" -ForegroundColor Green
}
else {
    throw "Config not found in $Overlay"
}
# Step 2
Write-Host "Step 2: Render build yaml" -ForegroundColor Yellow

$rendered = Join-Path $env:TEMP "mosquizto-$Overlay-render.yaml"
$checkovReport = Join-Path $env:TEMP "mosquizto-$Overlay-checkov-report.json"
kubectl kustomize $overlayPath -o $rendered

if ($LASTEXITCODE -ne 0) {
    throw "Kustomize build failed: $overlayPath"
}else {
    Write-Host "Build success at $rendered" -ForegroundColor Green
}

# Step 3
Write-Host "Step 3: Validate via Kubeconform & Checkov" -ForegroundColor Yellow

kubeconform -strict -summary -kubernetes-version 1.33.0 $rendered

if ($LASTEXITCODE -ne 0){
    throw "Kubeconform validation failed: $Overlay"
}


Push-Location (Split-Path -Parent $rendered)
try {
    checkov --file $rendered --framework kubernetes -o cli -o json --output-file-path "console,$checkovReport"
    $checkovExitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}
Write-Output $checkovReport

if ($checkovExitCode -ne 0){
    throw "Checkov validation failed: $Overlay (exit code $checkovExitCode). See $checkovReport"
}
