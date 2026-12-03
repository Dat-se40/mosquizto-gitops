"""Positive and negative acceptance tests using the real validation tools."""
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

overlay, reports = (Path(x).resolve() for x in sys.argv[1:3])
reports.mkdir(parents=True, exist_ok=True)
validator = Path(__file__).resolve().parents[1] / "validate-overlay.sh"
rendered = subprocess.check_output(["kustomize", "build", str(overlay)], text=True)
backend = next(o for o in yaml.safe_load_all(rendered) if o and o.get("kind") == "Rollout" and o["metadata"]["name"] == "mosquizto-backend")
image = backend["spec"]["template"]["spec"]["containers"][0]["image"]
results = {}


def validate(name, path, expected_code):
    report = reports / name
    report.mkdir(exist_ok=True)
    with report.joinpath("console.log").open("w") as console:
        env = dict(os.environ)
        policy = overlay / ".checkov.yaml"
        if policy.is_file():
            env["CHECKOV_CONFIG_FILE"] = str(policy)
        result = subprocess.run(["bash", str(validator), "--expected-image", image, str(path), str(report)],
                                stdout=console, stderr=subprocess.STDOUT, timeout=240, env=env)
    assert result.returncode == expected_code, f"{name}: expected {expected_code}, got {result.returncode}; inspect {report}"
    summary = json.loads(report.joinpath("validation-summary.json").read_text())
    results[name] = summary
    print(f"PASS {name}: gate exit {result.returncode}", flush=True)
    return report, summary


validate("valid", overlay, 0)
for name, operation in [("privilege-escalation", {"op": "replace", "path": "/spec/template/spec/containers/0/securityContext/allowPrivilegeEscalation", "value": True}),
                         ("invalid-schema", {"op": "replace", "path": "/spec/replicas", "value": "invalid-integer"})]:
    fixture = reports / ("fixture-" + name)
    fixture.mkdir(exist_ok=True)
    fixture.joinpath("kustomization.yaml").write_text(yaml.safe_dump({
        "apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization",
        "resources": [os.path.relpath(overlay, fixture)],
        "patches": [{"target": {"group": "argoproj.io", "kind": "Rollout", "name": "mosquizto-backend"}, "patch": yaml.safe_dump([operation])}]}))
    report, summary = validate(name, fixture, 10)
    if name == "privilege-escalation":
        assert summary["kubeconform_exit_code"] == 0 and summary["checkov_exit_code"] != 0
        checks = json.loads(report.joinpath("checkov-report.json").read_text())
        assert any(c["check_id"] == "CKV_K8S_20" and "mosquizto-backend" in c["resource"] for c in checks["results"]["failed_checks"])
    else:
        assert summary["kubeconform_exit_code"] != 0
reports.joinpath("acceptance.json").write_text(json.dumps(results, indent=2) + "\n")
print("Real gate acceptance passed: valid overlay passes; unsafe Rollout and invalid schema are blocked.", flush=True)
