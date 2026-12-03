[CmdletBinding()]
param([Parameter(Mandatory)][string]$Context)
$ErrorActionPreference = 'Stop'
$version = 'v1.10.2'
$existingRaw = & kubectl --context=$Context get deployments -A -l app.kubernetes.io/name=argo-rollouts -o json
if ($LASTEXITCODE -ne 0) { throw 'Cannot check existing Rollouts controllers' }
foreach ($existing in ($existingRaw -join "`n" | ConvertFrom-Json).items) {
    if ($existing.metadata.namespace -ne 'argo-rollouts' -or $existing.spec.template.spec.containers[0].image -ne "quay.io/argoproj/argo-rollouts:$version") {
        throw 'A different Rollouts installation exists; coordinate ownership before installing or upgrading'
    }
}
$sha256 = 'b8280994791eaee7eb91c8b84450efcc6e0292fca5aafc18c1b0ebc5d18dbefe'
$manifest = Join-Path ([IO.Path]::GetTempPath()) ('argo-rollouts-' + [guid]::NewGuid().ToString('N') + '.yaml')
try {
    Invoke-WebRequest "https://github.com/argoproj/argo-rollouts/releases/download/$version/install.yaml" -UseBasicParsing -OutFile $manifest
    if ((Get-FileHash -LiteralPath $manifest -Algorithm SHA256).Hash.ToLowerInvariant() -ne $sha256) {
        throw 'Pinned Argo Rollouts manifest checksum mismatch'
    }
    $namespaceYaml = & kubectl --context=$Context create namespace argo-rollouts --dry-run=client -o yaml
    if ($LASTEXITCODE -ne 0) { throw 'Cannot render Rollouts namespace' }
    $namespaceYaml | & kubectl --context=$Context apply -f -
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create Rollouts namespace' }
    & kubectl --context=$Context -n argo-rollouts apply --server-side --dry-run=server -f $manifest
    if ($LASTEXITCODE -ne 0) { throw 'Argo Rollouts server validation failed' }
    & kubectl --context=$Context -n argo-rollouts apply --server-side -f $manifest
    if ($LASTEXITCODE -ne 0) { throw 'Cannot install Argo Rollouts' }
    & kubectl --context=$Context wait --for=condition=Established crd/rollouts.argoproj.io --timeout=60s
    if ($LASTEXITCODE -ne 0) { throw 'Rollout CRD is not established' }
    & kubectl --context=$Context -n argo-rollouts rollout status deployment/argo-rollouts --timeout=300s
    if ($LASTEXITCODE -ne 0) { throw 'Rollouts controller is not ready' }
} finally {
    if (Test-Path -LiteralPath $manifest) { Remove-Item -LiteralPath $manifest }
}
