# Blue/green trên EKS

Backend dùng `Rollout/mosquizto-backend` trong namespace `mosquizto-eks`.
PostgreSQL, Redis, Meilisearch và Qdrant vẫn là Deployment dùng PVC hiện có.

- `mosquizto-service`: active, giữ nguyên LoadBalancer và URL backend.
- `mosquizto-preview`: preview, ClusterIP, kiểm tra bằng port-forward.
- Một replica mỗi revision; trong lúc cập nhật sẽ có cả active và preview.
- `autoPromotionEnabled: false`: revision mới chờ promote thủ công.
- `scaleDownDelaySeconds: 30`: giữ revision cũ thêm 30 giây sau khi chuyển Service.
- Image vẫn pin digest ECR. Hai revision dùng chung database; migration schema
  phải tương thích đồng thời với phiên bản cũ và mới. Rollback ứng dụng không
  tự rollback dữ liệu hoặc Flyway migration.

## Cài platform một lần

Chạy từ repo GitOps với AWS credentials/context hợp lệ:

```powershell
./bootstrap/Install-ArgoRollouts.ps1 -Context mosquizto-eks
kubectl --context=mosquizto-eks apply -k bootstrap/eks-review
```

Installer pin Argo Rollouts `v1.10.2`, kiểm tra SHA-256 manifest chính thức,
server dry-run rồi cài CRD/controller trong `argo-rollouts`. Kiểm tra controller
hiện có trước khi cài; không cài chồng một bản khác do thành viên nhóm quản lý.
AppProject chỉ thêm quyền namespaced `argoproj.io/Rollout`; platform CRD/RBAC
được cài riêng. Application bỏ qua đúng selector hash của hai Service và bật
`RespectIgnoreDifferences=true` để không ghi đè việc chuyển traffic.

Kustomize chuyển riêng Deployment backend của base thành Rollout. Cấu hình
`kustomizeconfig.yaml` xử lý digest và tham chiếu ConfigMap có hash trong CRD;
base và các overlay local vẫn dùng loại workload cũ của chúng.

## Xem trạng thái, kiểm tra preview và promote

Cài kubectl plugin Argo Rollouts cùng phiên bản trước khi dùng các lệnh
`kubectl argo rollouts`. Lệnh `kubectl rollout status` thông thường chỉ dùng
cho Deployment của các dependency.

```powershell
kubectl --context=mosquizto-eks -n mosquizto-eks get rollout,rs,pods,svc,pvc
kubectl argo rollouts --context=mosquizto-eks -n mosquizto-eks get rollout mosquizto-backend
kubectl --context=mosquizto-eks -n mosquizto-eks port-forward service/mosquizto-preview 18081:8080
```

Giữ terminal port-forward mở và kiểm tra `http://localhost:18081/v3/api-docs`.
Sau thay đổi Pod template/image qua Git và Argo sync, rollout phải ở trạng thái
Paused; selector hash active vẫn là revision cũ, preview là revision mới.
Chỉ promote khi preview đã Ready và kiểm tra API đạt:

```powershell
kubectl argo rollouts --context=mosquizto-eks -n mosquizto-eks promote mosquizto-backend
kubectl argo rollouts --context=mosquizto-eks -n mosquizto-eks status mosquizto-backend --timeout=360s
kubectl --context=mosquizto-eks -n mosquizto-eks get service mosquizto-service mosquizto-preview -o yaml
```

Sau promote, hai Service cùng trỏ hash mới; ReplicaSet cũ giảm về 0 sau delay.
Khi preview lỗi, có thể abort trước promote:

```powershell
kubectl argo rollouts --context=mosquizto-eks -n mosquizto-eks abort mosquizto-backend
```

Để trở về phiên bản trước lâu dài, revert commit image/template trong Git rồi
sync Argo. Abort giữ traffic active nhưng không tự sửa desired state trong Git.
Lần tạo Rollout đầu tiên chưa có active revision cũ nên không phải phép kiểm
thử chờ promote; cần thêm một thay đổi template để kiểm tra blue/green thật.

## Dashboard và Pod active

```powershell
kubectl argo rollouts --context=mosquizto-eks -n mosquizto-eks dashboard --port 3100
```

Mở `http://localhost:3100/rollouts`. Dashboard chạy trên máy bạn và đọc/điều
khiển Rollout trên EKS bằng kubeconfig; giữ terminal mở. Không cần tạo thêm AWS
LoadBalancer cho dashboard. Với máy hiện tại, plugin Linux đã tải/kiểm tra digest
ở `.tools/eks-apply/rollouts/kubectl-argo-rollouts-linux-amd64` trong workspace.
Từ PowerShell có thể mở lại bằng:

```powershell
wsl.exe -d Ubuntu --exec env AWS_SHARED_CREDENTIALS_FILE=/mnt/d/uselessTool/DevOps/NT548/mosquizto-infra/.aws/credentials AWS_PROFILE=default /mnt/d/uselessTool/DevOps/NT548/.tools/eks-apply/rollouts/kubectl-argo-rollouts-linux-amd64 --context arn:aws:eks:us-east-1:821278618825:cluster/project11-eks-cluster -n mosquizto-eks dashboard --port 3100
```

Để đọc log/biến môi trường đúng Pod đang nhận traffic active:

```powershell
$activePod = ./operations/eks/Get-ActiveBackendPod.ps1 -Context mosquizto-eks
kubectl --context=mosquizto-eks -n mosquizto-eks exec $activePod -- printenv SERVER_URL
kubectl --context=mosquizto-eks -n mosquizto-eks logs $activePod --since=15m | Select-String 'Embedding ready'
```

Sync Job search chỉ được phép chạy khi Rollout Healthy và đã promote hoàn toàn;
script kiểm tra digest Git/live và trạng thái trước khi tạo Job.

## Kết quả kiểm thử ngày 04/12/2026

Đã kiểm tra revision template thứ hai chờ `BlueGreenPause`: active hash
`c766c557c`, preview hash `bf6897764`, cả hai Ready và HTTP 200. Sau Promote,
hai Service cùng trỏ hash mới, Rollout Healthy, ReplicaSet cũ về 0 sau delay.
19/19 request lấy mẫu quanh lúc chuyển traffic trả 200. Thử nghiệm giữ nguyên
image digest, chỉ đổi annotation `mosquizto.io/release`; chưa chứng minh một
image ứng dụng mới tương thích database hoặc pipeline Jenkins hoạt động.

Tham khảo chính thức: [blue/green](https://argo-rollouts.readthedocs.io/en/stable/features/bluegreen/),
[migration](https://argo-rollouts.readthedocs.io/en/stable/migrating/),
[Kustomize](https://argo-rollouts.readthedocs.io/en/stable/features/kustomize/),
[release v1.10.2](https://github.com/argoproj/argo-rollouts/releases/tag/v1.10.2).
