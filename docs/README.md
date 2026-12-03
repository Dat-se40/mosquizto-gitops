# Tài liệu Mosquizto GitOps

## Nhánh triển khai và CI — 04/12/2026

`eks-argocd` là nhánh thử nghiệm; phần EKS blue/green đã hợp nhất vào `main`.
Argo CD và Jenkins cập nhật GitOps cùng dùng `main`. CI riêng của GitOps chạy
GitHub Actions, gọi `operations/check/validate-overlay.sh`; Jenkins cũng gọi
script này trong repo GitOps, không giữ logic validate trùng ở backend.
Xem [luồng CI, policy lab và kiểm thử gate](VALIDATION_CI.md).

Các mốc bên dưới ghi lại trạng thái tại thời điểm thử nghiệm trước khi hợp nhất.

## Blue/green EKS đã kiểm thử — 04/12/2026

- Argo Rollouts controller/CLI `v1.10.2`; asset tải từ release chính thức,
  SHA-256 đối chiếu với digest asset GitHub. Controller trong `argo-rollouts`.
- Commit `4f0e4a2` chuyển backend EKS thành `Rollout/mosquizto-backend`;
  Deployment cũ chỉ được xóa sau khi Rollout Healthy, active/preview HTTP 200
  và EndpointSlice active chỉ trỏ Pod của Rollout. Bốn dependency/PVC giữ nguyên.
- Commit `a06fa9c` đổi annotation template từ `bluegreen-1` sang `bluegreen-2`,
  giữ nguyên image digest. Đây là kiểm thử cơ chế deployment, chưa phải release
  tính năng ứng dụng mới hoặc kiểm thử pipeline Jenkins.
- Trước Promote: `BlueGreenPause`, active hash `c766c557c`, preview hash
  `bf6897764`, cả hai revision 1/1 Ready, hai Service trả HTTP 200.
- Script search sync đã được thử trên trạng thái Paused: từ chối đúng trước
  khi tạo Job, tránh dùng image chưa được promote để ghi dữ liệu search.
- Sau Promote: Rollout Healthy, hai Service trỏ `bf6897764`, ReplicaSet cũ
  0 replica sau khoảng giữ 30 giây. 19/19 request HTTP trong lượt lấy mẫu quanh
  thời điểm chuyển traffic trả 200; đây không phải kiểm thử tải hay cam kết
  không downtime trong mọi tình huống. ONNX khởi tạo thành công, 384 chiều.
- Dashboard `http://localhost:3100/rollouts` chạy trên máy người vận hành,
  kết nối namespace EKS; không cấp thêm LoadBalancer public cho dashboard.
- Xem [quy trình preview/promote/abort và mở lại dashboard](BLUEGREEN_EKS.md).
  CI gate kubeconform/Checkov và Jenkins end-to-end vẫn chưa nghiệm thu.

## Kiểm tra lại EKS — 04/12/2026

- Đã đối chiếu credentials mới với account lab hiện tại. Hai worker EC2 mới
  chạy nhưng chưa join EKS; console log trước khi mở lại Lab ghi SCP từ chối
  `ec2:DescribeInstances`. Sau một lần reboot đúng hai worker hiện tại, log
  bootstrap mới thành công và cả hai Node Ready. Không thay IAM/SCP/nodegroup.
- Commit manifest `77d4e17` đã push lên `eks-argocd` và sync thủ công qua Argo CD.
  Application `mosquizto-eks` Synced/Healthy; backend, PostgreSQL, Redis,
  Meilisearch và Qdrant đều 1/1 Ready, không restart ở thời điểm kiểm tra.
- Bốn PVC Bound với `mosquizto-gp3`. Bài test storage riêng đã ghi dữ liệu,
  tạo lại Pod và đọc lại thành công; PVC/PV/volume EBS kiểm thử đã được dọn.
- Image bootstrap thủ công từ backend `f07ddc9bc3f085ce85f3f3bd81ec46510310e15f`,
  tag ECR `bootstrap-f07ddc9-0c18d98a`, digest
  `sha256:ee1dfe7365301911b7d72cb7a782fa057c6a73f6d2e01fc5abb840f18d40f56b`.
  Đã đối chiếu digest với ECR, Linux amd64, UID 10001 và model offline.
- Server dry-run hợp lệ cho 17 resources. API public `/v3/api-docs` trả HTTP 200
  với 86 paths, URL trong OpenAPI khớp Service LoadBalancer hiện tại. Log backend
  xác nhận `Embedding ready`, revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`,
  384 chiều. Đây chưa phải kiểm thử toàn bộ API hoặc flow email.
- Prometheus và Grafana Pod Ready; truy vấn
  `kube_pod_status_ready{namespace="mosquizto-eks",condition="true"}` trả 1 cho
  cả năm Pod. Chưa kiểm tra dashboard Grafana hoặc JVM metrics của ứng dụng.
- `SERVER_URL` nay dùng ConfigMap generator có hash, chỉ backend tham chiếu;
  thay URL qua Git và Argo sẽ tự rollout backend. Xem hướng dẫn vận hành đã cập nhật.
- Docker build bỏ qua Maven tests. Chưa nghiệm thu Jenkins end-to-end, CI gate
  kubeconform/Checkov cho EKS hoặc Rollouts blue/green; baseline vẫn là Deployment
  với Argo sync thủ công và không prune.

- [Hướng dẫn vận hành EKS lab](VAN_HANH_EKS_LAB.md): mở lại Lab, credentials/IP, WSL/Ansible, phục hồi worker, storage, Argo CD, ứng dụng, URL public và monitoring; kèm kết quả nghiệm thu ngày 04/11/2026.
- [Tiến độ ngày 05/11/2026](5_11_2026.md): phần đã có kết quả, phần chưa xác minh và công việc tiếp theo.
- [Triển khai overlay EKS](../overlays/eks/README.md): cấu hình manifest, cấp Secret và bootstrap Argo CD.

Kết quả nghiệm thu có mốc thời gian, không chứng minh trạng thái AWS hiện tại. Hướng dẫn vận hành chỉ thực thi thay đổi tài nguyên khi người vận hành chủ động chạy lệnh.

## Chuyển tiếp từ thử nghiệm local sang EKS — 03/12/2026

Nhánh thử nghiệm là `argo-local-test`; nhánh làm việc EKS là `eks-argocd`.

- Commit `5c4ce93` harden backend local: UID/GID 10001, seccomp RuntimeDefault,
  bỏ capabilities, chặn tăng quyền, không mount token, root filesystem chỉ đọc,
  volume `/tmp` và liveness probe. Đã kiểm tra backend Ready, HTTP 200 và các
  quyền thực tế trong container. Image local cũ dùng UID 101, khác Dockerfile
  hiện tại; cần kiểm tra image và đường dẫn cache thực tế trước khi áp dụng EKS.
- Sau commit `79d13ef`, hai Application local đã Synced/Healthy và Rollouts lab
  được khôi phục 3/3 Ready sau lượt tạm dừng để giảm tải Minikube.
- Commit `5baceab` bổ sung controls cho dependency và ngoại lệ thử nghiệm:
  kubeconform 16/16 hợp lệ, Checkov 417 pass, 0 fail, 30 skipped; rule NetworkPolicy
  bị loại khỏi scan theo policy local. Negative test bật privilege escalation
  trên bản render tạm trả exit 1. Runtime của lượt thay đổi dependency này chưa
  được xác nhận vì API Minikube timeout khi gần hết tài nguyên.
- Các ngoại lệ local nằm trong overlay `local-argocd`. Đã kiểm tra chúng không
  xuất hiện trong bản render EKS. Không merge nguyên nhánh local hoặc sao chép
  các skip sang EKS; xem xét riêng UID/PVC, writable paths, digest, Secret và CNI.
- Script chạy local chưa phải CI integration. Công việc tiếp theo là đưa
  kubeconform + Checkov vào CI, có schema cho Rollout CRD, lưu report và xác nhận
  cả case pass lẫn case fail trước khi cập nhật nhánh Argo theo dõi.
- Rollouts đã thử là canary, chưa phải blue/green. Cần triển khai blueGreen,
  Service active/preview và AppProject cho phép namespaced argoproj.io/Rollout
  cùng Service; sau đó kiểm thử preview, promote và chuyển traffic.
- Baseline nhánh EKS hiện vẫn dùng Deployment, Service LoadBalancer và image ECR
  pin digest. Giữ các giá trị đã có khi thiết kế thay đổi; chưa kiểm tra trạng
  thái AWS trong lượt chuyển nhánh này. Deploy hoặc sửa hạ tầng AWS cần được
  người dùng cho phép riêng.
