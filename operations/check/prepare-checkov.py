"""Scan inline Rollout Pod templates with Checkov's Deployment checks.

The generated file is scanner input only. Rendered deployment YAML is unchanged.
"""
import argparse
import copy
import json
from pathlib import Path

import yaml


def prepare(source, destination, mapping_file):
    documents = [d for d in yaml.safe_load_all(Path(source).read_text(encoding="utf-8")) if d]
    if not documents or any(not isinstance(d, dict) or "kind" not in d for d in documents):
        raise ValueError("Rendered input must contain Kubernetes objects")
    projected = []
    mapping = []
    for document in documents:
        result = copy.deepcopy(document)
        if document.get("apiVersion") == "argoproj.io/v1alpha1" and document["kind"] == "Rollout":
            spec = document.get("spec", {})
            if not spec.get("template", {}).get("spec", {}).get("containers") or spec.get("workloadRef"):
                raise ValueError("Rollout scanning requires an inline Pod template; workloadRef is not supported")
            result["apiVersion"] = "apps/v1"
            result["kind"] = "Deployment"
            result["spec"] = {key: copy.deepcopy(spec[key]) for key in ("replicas", "selector", "template") if key in spec}
            result["metadata"].setdefault("annotations", {})["mosquizto.io/checkov-source-kind"] = "Rollout"
            mapping.append({"namespace": document["metadata"].get("namespace", "default"),
                            "name": document["metadata"]["name"], "source_kind": "Rollout", "scan_kind": "Deployment"})
        projected.append(result)
    Path(destination).write_text(yaml.safe_dump_all(projected, sort_keys=False), encoding="utf-8")
    Path(mapping_file).write_text(json.dumps(mapping, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("destination")
    parser.add_argument("mapping")
    args = parser.parse_args()
    prepare(args.source, args.destination, args.mapping)
