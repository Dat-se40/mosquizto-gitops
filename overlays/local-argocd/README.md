# Local Argo CD experiment

This overlay is the local experiment on branch `argo-local-test`. Its Checkov
exceptions are accepted for this experiment only. A passing gate does not mean
that these exceptions have been resolved or approved for EKS.

## Validate

From the GitOps repository root on Windows, with kubectl, kubeconform and Checkov
on PATH:

```powershell
.\operations\check\validate_overlays.ps1 -Overlay local-argocd
```

The script renders Kustomize, validates Kubernetes schemas and runs Checkov.
It loads `checkov-policy.yaml` only from the selected overlay. Scan reports and
rendered YAML go to the system temporary directory. Checkov findings that are
not explicitly suppressed still fail the script; soft-fail is disabled.

## Implemented controls

- The backend runs as UID/GID 10001, with a read-only root filesystem and a
  writable `/tmp` for Java/native caches, no capabilities, no privilege
  escalation, RuntimeDefault seccomp, no service-account token and health probes.
- PostgreSQL, Redis, Meilisearch and Qdrant retain their vendor entrypoints and
  existing PVC ownership. Their local patches add startup/liveness probes,
  RuntimeDefault seccomp, no privilege escalation, no service-account token and
  removal of NET_RAW. Probes reuse the already configured readiness mechanisms.

## Accepted local exceptions and EKS follow-up

Resource annotations identify each exception and reason. They exist only in the
local patches, not in base or shared dependencies:

- `CKV_K8S_15`: keep cached/preloaded images and the backend's Never pull policy.
  For EKS, use the actual registry and agree a pull policy with immutable images.
- `CKV_K8S_43`: image digest pinning is deferred for this quick local experiment.
  Pin verified registry digests before EKS delivery.
- `CKV_K8S_14` on Qdrant: retain the existing latest image for the experiment.
  Select a tested release and digest before EKS.
- `CKV_K8S_22`, `CKV_K8S_23`, `CKV_K8S_37`, `CKV_K8S_40` on dependencies:
  retain vendor writable paths, UID/PVC ownership and initialization capabilities.
  Validate image-specific non-root execution, volume permissions, writable
  mounts and remaining capabilities before EKS; do not blindly assign UID 10001
  to database images or existing data directories.
- `CKV_K8S_35` on backend, PostgreSQL and Meilisearch: retain current secretKeyRef
  environment variables. Review file-based secret delivery and application
  support for EKS with the application owner.
- `CKV2_K8S_6` in this overlay's scanner policy: network isolation is deferred.
  For EKS, coordinate a CNI that enforces NetworkPolicy, implement required DNS
  and application traffic rules and test both allowed and denied connections.

Do not copy these annotations or the local scanner policy into EKS. Render and
scan the EKS overlay separately, then review its own findings and policy.

## CI integration still required

This is currently a PowerShell validation command, not a completed Jenkins gate.
Coordinate a Linux-compatible validation stage with Huy before the GitOps push,
and require validation on manifest-change PRs. Verify that an unsuppressed failure
blocks the GitOps update, as well as that an accepted manifest passes.
