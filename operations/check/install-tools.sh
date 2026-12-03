#!/usr/bin/env bash
# Isolated Linux amd64 tool installation; caller controls the destination.
set -euo pipefail
[[ $# == 1 ]] || { echo "Usage: $0 TOOL_DIRECTORY" >&2; exit 2; }
tools_dir=$(mkdir -p "$1" && cd "$1" && pwd)
work_dir=$(mktemp -d)
trap 'rm -f -- "$work_dir/kustomize.tgz" "$work_dir/kubeconform.tgz"; rmdir "$work_dir"' EXIT
curl --fail --location --retry 3 --silent --show-error \
  https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2Fv5.8.1/kustomize_v5.8.1_linux_amd64.tar.gz \
  -o "$work_dir/kustomize.tgz"
echo "029a7f0f4e1932c52a0476cf02a0fd855c0bb85694b82c338fc648dcb53a819d  $work_dir/kustomize.tgz" | sha256sum --check
curl --fail --location --retry 3 --silent --show-error \
  https://github.com/yannh/kubeconform/releases/download/v0.8.0/kubeconform-linux-amd64.tar.gz \
  -o "$work_dir/kubeconform.tgz"
echo "9bc2bffbf71f261128533edaf912153948b7ff238f9a531ae6d34466ec287883  $work_dir/kubeconform.tgz" | sha256sum --check
tar -xzf "$work_dir/kustomize.tgz" -C "$tools_dir" kustomize
tar -xzf "$work_dir/kubeconform.tgz" -C "$tools_dir" kubeconform
python3 -m venv "$tools_dir/venv"
"$tools_dir/venv/bin/python" -m pip install --disable-pip-version-check checkov==3.4.14 PyYAML==6.0.3
echo "Tools installed. Add $tools_dir/venv/bin and $tools_dir to PATH."
