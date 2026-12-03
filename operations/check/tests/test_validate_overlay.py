"""Offline contracts for the shared GitOps validation gate."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Linux/WSL Bash")
class ValidateGitopsOverlayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mosquizto ci ")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ci_dir = Path(__file__).resolve().parents[1]
        self.script = self.ci_dir / "validate-overlay.sh"
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()

        self.gitops_repo = self.root / "gitops-repo"
        self.overlay = self.gitops_repo / "overlays" / "eks"
        self.overlay.mkdir(parents=True)
        (self.overlay / "kustomization.yaml").write_text("apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\n")
        subprocess.run(["git", "init", "-q", str(self.gitops_repo)], check=True)

        self.report_dir = self.root / "reports"
        self.rendered_yaml = (
            "apiVersion: argoproj.io/v1alpha1\n"
            "kind: Rollout\n"
            "metadata:\n"
            "  name: mosquizto-backend\n"
            "spec:\n"
            "  template:\n"
            "    spec:\n"
            "      containers:\n"
            "        - name: mosquizto-backend\n"
            "          image: 821278618825.dkr.ecr.us-east-1.amazonaws.com/mosquizto-backend@sha256:"
            + "a" * 64
            + "\n"
        )
        (self.root / "mock-rendered.yaml").write_text(self.rendered_yaml)

        self.env = dict(
            os.environ,
            PATH=str(self.bin_dir) + os.pathsep + os.environ["PATH"],
            MOCK_ROOT=str(self.root),
            PYTHONDONTWRITEBYTECODE="1",
        )

        self.command(
            "kustomize",
            """#!/usr/bin/env bash
set -eu
[[ ${MOCK_KUSTOMIZE_EXIT:-0} == 0 ]] || exit "$MOCK_KUSTOMIZE_EXIT"
cat "$MOCK_ROOT/mock-rendered.yaml"
""",
        )
        self.command(
            "kubeconform",
            """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$@" > "$MOCK_ROOT/kubeconform-args.txt"
printf '{"resources": [], "summary": {"valid": 1, "invalid": 0, "errors": 0, "skipped": 0}}\\n'
exit "${MOCK_KUBECONFORM_EXIT:-0}"
""",
        )
        self.command(
            "checkov",
            """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$@" > "$MOCK_ROOT/checkov-args.txt"
prev=''
for arg in "$@"; do
    if [[ $prev == --output-file-path && ${MOCK_MISSING_REPORT:-0} != 1 ]]; then
        json_out="${arg#*,}"
        mkdir -p "$(dirname "$json_out")"
        printf '{"summary": {"passed": 10, "failed": 0}}\\n' > "$json_out"
    fi
    prev="$arg"
done
echo "checkov mock cli summary"
exit "${MOCK_CHECKOV_EXIT:-0}"
""",
        )

    def command(self, name, script):
        path = self.bin_dir / name
        path.write_text(script)
        path.chmod(0o700)

    def run_validate(self, *args, **extra_env):
        return subprocess.run(
            ["bash", str(self.script), *args],
            cwd="/tmp",
            env=dict(self.env, **extra_env),
            capture_output=True,
            text=True,
        )

    def test_happy_path_auto_detects_checkov_config_and_crd_catalog(self):
        cfg = self.gitops_repo / ".checkov.yaml"
        cfg.write_text("framework:\n  - kubernetes\n")
        expected_image = "821278618825.dkr.ecr.us-east-1.amazonaws.com/mosquizto-backend@sha256:" + "a" * 64

        result = self.run_validate("--expected-image", expected_image, str(self.overlay), str(self.report_dir))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        kc_args = (self.root / "kubeconform-args.txt").read_text()
        self.assertIn("-strict", kc_args)
        self.assertIn("https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json\n", kc_args)

        ckv_args = (self.root / "checkov-args.txt").read_text()
        self.assertIn("--config-file", ckv_args)
        self.assertIn(str(cfg.resolve()), ckv_args)
        self.assertIn("--framework", ckv_args)
        self.assertIn("kubernetes", ckv_args)

        summary = json.loads((self.report_dir / "validation-summary.json").read_text())
        self.assertEqual(summary["status"], "passed")
        self.assertEqual(summary["image_verified"], "passed")
        self.assertEqual(summary["kubeconform_exit_code"], 0)
        self.assertEqual(summary["checkov_exit_code"], 0)
        self.assertTrue((self.report_dir / "kubeconform-report.json").is_file())
        self.assertTrue((self.report_dir / "checkov-report.json").is_file())
        self.assertTrue((self.report_dir / "rendered-overlay.yaml").is_file())

    def test_missing_expected_image_fails_closed(self):
        wrong_image = "821278618825.dkr.ecr.us-east-1.amazonaws.com/mosquizto-backend@sha256:" + "b" * 64
        result = self.run_validate("--expected-image", wrong_image, str(self.overlay), str(self.report_dir))
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        summary = json.loads((self.report_dir / "validation-summary.json").read_text())
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["image_verified"], "failed")

    def test_kubeconform_failure_blocks_and_still_runs_checkov(self):
        result = self.run_validate(str(self.overlay), str(self.report_dir), MOCK_KUBECONFORM_EXIT="1")
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        summary = json.loads((self.report_dir / "validation-summary.json").read_text())
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["kubeconform_exit_code"], 1)
        self.assertEqual(summary["checkov_exit_code"], 0)
        self.assertTrue((self.report_dir / "checkov-report.json").is_file())

    def test_checkov_failure_blocks_commit_push(self):
        result = self.run_validate(str(self.overlay), str(self.report_dir), MOCK_CHECKOV_EXIT="1")
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        summary = json.loads((self.report_dir / "validation-summary.json").read_text())
        self.assertEqual(summary["status"], "failed")
        self.assertEqual(summary["kubeconform_exit_code"], 0)
        self.assertEqual(summary["checkov_exit_code"], 1)

    def test_kustomize_failure_stops_immediately(self):
        result = self.run_validate(str(self.overlay), str(self.report_dir), MOCK_KUSTOMIZE_EXIT="1")
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        self.assertFalse((self.report_dir / "rendered-overlay.yaml").exists())

    def test_invalid_arguments_return_usage_error(self):
        self.assertEqual(self.run_validate().returncode, 2)
        self.assertEqual(self.run_validate(str(self.root / "nonexistent")).returncode, 2)

    def test_zero_exit_without_scanner_report_is_blocked(self):
        result = self.run_validate(str(self.overlay), str(self.report_dir), MOCK_MISSING_REPORT="1")
        self.assertEqual(result.returncode, 10, result.stdout + result.stderr)
        self.assertIn("incomplete scanner reports", result.stderr)

    def test_overlay_policy_precedes_repository_policy(self):
        (self.gitops_repo / ".checkov.yaml").write_text("framework: [kubernetes]\n")
        config = self.overlay / ".checkov.yaml"
        config.write_text("skip-check: [CKV2_K8S_6]\n")
        result = self.run_validate(str(self.overlay), str(self.report_dir))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads((self.report_dir / "validation-summary.json").read_text())["checkov_config"], str(config))

    def test_remote_crd_catalog_can_be_disabled(self):
        result = self.run_validate(str(self.overlay), str(self.report_dir), KUBECONFORM_CRD_CATALOG="")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("datreeio", (self.root / "kubeconform-args.txt").read_text())



if __name__ == "__main__":
    unittest.main()
