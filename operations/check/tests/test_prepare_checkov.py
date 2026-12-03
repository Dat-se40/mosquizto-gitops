import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import yaml

spec = importlib.util.spec_from_file_location("prepare_checkov", Path(__file__).resolve().parents[1] / "prepare-checkov.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RolloutScanTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rollout = {"apiVersion": "argoproj.io/v1alpha1", "kind": "Rollout",
                        "metadata": {"name": "backend", "namespace": "lab", "annotations": {"checkov.io/skip1": "CKV_K8S_35=test fixture"}},
                        "spec": {"replicas": 1, "selector": {"matchLabels": {"app": "backend"}},
                                 "strategy": {"blueGreen": {"activeService": "active"}},
                                 "template": {"spec": {"containers": [{"name": "backend", "image": "example/backend@sha256:" + "a" * 64,
                                                                       "securityContext": {"allowPrivilegeEscalation": True}}]}}}}

    def prepare(self, documents):
        self.root.joinpath("input.yaml").write_text(yaml.safe_dump_all(documents))
        module.prepare(self.root / "input.yaml", self.root / "scan.yaml", self.root / "mapping.json")
        return list(yaml.safe_load_all(self.root.joinpath("scan.yaml").read_text()))

    def test_projection_preserves_security_findings_and_source(self):
        original = copy.deepcopy(self.rollout)
        output = self.prepare([self.rollout])[0]
        self.assertEqual(output["kind"], "Deployment")
        self.assertEqual(output["spec"]["template"], original["spec"]["template"])
        self.assertNotIn("strategy", output["spec"])
        self.assertEqual(output["metadata"]["annotations"]["checkov.io/skip1"], original["metadata"]["annotations"]["checkov.io/skip1"])
        self.assertEqual(yaml.safe_load(self.root.joinpath("input.yaml").read_text()), original)
        self.assertEqual(json.loads(self.root.joinpath("mapping.json").read_text())[0]["source_kind"], "Rollout")

    def test_core_resources_are_unchanged(self):
        service = {"apiVersion": "v1", "kind": "Service", "metadata": {"name": "active"}, "spec": {"ports": [{"port": 8080}]}}
        self.assertEqual(self.prepare([service]), [service])

    def test_unscannable_rollout_fails_closed(self):
        self.rollout["spec"]["workloadRef"] = {"kind": "Deployment", "name": "external"}
        with self.assertRaisesRegex(ValueError, "inline Pod template"):
            self.prepare([self.rollout])

    def test_empty_input_fails_closed(self):
        with self.assertRaises(ValueError):
            self.prepare([])
