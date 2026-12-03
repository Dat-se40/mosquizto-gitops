[CmdletBinding()]
param([Parameter(Mandatory)][string]$Context)
$ErrorActionPreference = 'Stop'
$namespace = 'mosquizto-eks'
$raw = & kubectl --context=$Context -n $namespace get service mosquizto-service -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect active Service' }
$service = ($raw -join "`n") | ConvertFrom-Json
$hash = $service.spec.selector.'rollouts-pod-template-hash'
if ([string]::IsNullOrWhiteSpace($hash)) { throw 'Active Service is not yet managed by Rollouts' }
$raw = & kubectl --context=$Context -n $namespace get pods -l "app=mosquizto-backend,rollouts-pod-template-hash=$hash" -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect active backend Pods' }
$ready = @(($raw -join "`n" | ConvertFrom-Json).items | Where-Object {
    $_.status.phase -eq 'Running' -and @($_.status.conditions | Where-Object { $_.type -eq 'Ready' -and $_.status -eq 'True' }).Count -gt 0
})
if ($ready.Count -eq 0) { throw 'Active backend has no Ready Pod' }
$ready[0].metadata.name
