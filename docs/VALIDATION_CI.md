# Một script validate, hai nơi gọi

`operations/check/validate-overlay.sh` trong repo **GitOps** là nguồn logic duy nhất:
render Kustomize, xác nhận image khi được yêu cầu, kubeconform strict và Checkov.
Script trả 0 khi đạt, 10 khi gate chặn, 2 khi tham số/công cụ không hợp lệ.

- **GitOps GitHub Actions:** kiểm tra `overlays/eks` khi có PR vào `main`, push
  `main`, hoặc chạy thủ công. Chỉ đọc/validate/archive, không có AWS credentials,
  không build image, không apply vào cluster và không commit ngược.
- **Jenkins backend:** build/test/scan/push image, clone **GitOps main**, cập nhật
  digest, rồi gọi chính script trong clone GitOps trước commit/push. Không có
  bản sao script validate trong backend. Commit digest không có `[skip ci]`, nên
  CI GitOps vẫn kiểm tra commit đã được đẩy. Không tạo vòng lặp vì CI GitOps không push.
- **Argo CD:** theo dõi `main`, đồng bộ manifests. Backend vẫn chờ preview được
  kiểm tra và Promote thủ công; CI pass không tự động Promote.

Hai pipeline nhận các thay đổi khác nhau nhưng dùng chung một gate. Jenkins
chặn candidate digest trước khi ghi Git; Actions bảo vệ các thay đổi manifest
trực tiếp/PR và lưu kết quả cho commit GitOps. Không cần một Jenkins build thứ
hai cho repo GitOps.

## Toolchain và chạy local

Pin Kustomize 5.8.1, kubeconform 0.8.0, Checkov 3.4.14 và PyYAML 6.0.3.
Installer Linux amd64 kiểm tra checksum hai binary; Python packages ở venv riêng:

```bash
bash operations/check/install-tools.sh /path/to/gitops-tools
export PATH="/path/to/gitops-tools/venv/bin:/path/to/gitops-tools:$PATH"
bash operations/check/validate-overlay.sh overlays/eks /tmp/gitops-reports
python3 -B -m unittest discover -s operations/check/tests -v
python3 operations/check/tests/verify-real-gate.py overlays/eks /tmp/gitops-acceptance
```

Trên Windows, wrapper PowerShell gọi cùng script Linux qua WSL Ubuntu:

```powershell
./operations/check/validate_overlays.ps1 -Overlay eks -ToolsDirectory D:\uselessTool\DevOps\NT548\.tools\ci-validation-tools
```

`ToolsDirectory` cần chứa `kustomize`, `kubeconform`, `venv/bin/checkov` và Python
có PyYAML. Có thể bỏ tham số này khi các tool đã nằm trong PATH của WSL.

CI hiện chỉ gate overlay EKS đang được triển khai. Overlay local/local-onnx cần
runtime Secret riêng, không nằm trong workflow này; script vẫn nhận đường dẫn
overlay khác khi người vận hành đã chuẩn bị input và policy phù hợp.

## Rollout không bị bỏ lọt

Checkov 3.4.14 không liệt kê Rollout trong các container workload được hỗ trợ.
`prepare-checkov.py` tạo **scanner input riêng**, chuyển inline Pod template của
Rollout sang dạng Deployment, giữ nguyên image, labels, security context, env,
volumes và annotations. Kubeconform vẫn validate YAML Rollout gốc với CRD schema;
không apply scanner input. Rollout dùng workloadRef không được hỗ trợ và làm
gate lỗi thay vì được bỏ qua.

Reports gồm manifest gốc, scanner input, mapping Rollout, kubeconform JSON,
Checkov JSON và `validation-summary.json`. Thiếu report, report không hợp lệ,
không có check pass hoặc có parsing/schema errors đều bị chặn. CI archive cả
report khi fail; không đưa report hoặc Secret thật vào Git.

Kiểm thử với tool thật gồm overlay hợp lệ phải pass, sửa
`allowPrivilegeEscalation: true` **bên trong Rollout** phải bị CKV_K8S_20 chặn,
và `replicas` sai kiểu phải bị kubeconform chặn. Các fixture không được deploy.

## Ngoại lệ riêng cho EKS lab

Policy `overlays/eks/.checkov.yaml` chỉ bỏ CKV2_K8S_6 vì chưa xác nhận enforcement
NetworkPolicy của AWS VPC CNI. Không tạo allow-all NetworkPolicy để lấy kết quả xanh.
Trước production phải thiết kế/test traffic và bật enforcement phù hợp.

17 ngoại lệ theo resource nằm trong annotations, kèm lý do:

- PostgreSQL: root/high UID/read-only rootfs/drop ALL còn phụ thuộc entrypoint
  và quyền dữ liệu PVC đang tồn tại; password hiện dùng environment (5).
- Redis: cùng giới hạn entrypoint/PVC và writable paths (4).
- Meilisearch: chưa nghiệm thu non-root/high UID/read-only rootfs; master key
  hiện dùng environment (4).
- Qdrant: chưa nghiệm thu non-root/high UID/read-only rootfs (3).
- Backend: Spring hiện lấy Secret qua environment (1).

Các controls privilege escalation, NET_RAW, seccomp, ServiceAccount token, probes
và image digest vẫn được kiểm tra. Backend chạy non-root UID 10001, drop ALL,
read-only rootfs với `/tmp` writable. Dependency digest lấy từ các Pod Ready
đang chạy, không đoán tag hoặc dùng `latest`. Đây là baseline EKS **lab**, không
phải chứng nhận cấu hình production hoặc không còn rủi ro.

Branch protection/required check là cấu hình GitHub riêng; thêm workflow chưa
tự bật cơ chế chặn merge. Jenkins end-to-end còn cần nghiệm thu bằng build thật.
