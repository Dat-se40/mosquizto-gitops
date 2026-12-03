# Tài liệu Mosquizto GitOps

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
