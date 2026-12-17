# GitHub 工作方式（维护者 / AI Agent 必读）

本 fork 的维护以 **GitHub + GitHub Actions 为主，本地为辅**。本地只用于浏览器/CDP、真实生成等必须在宿主上跑的验收；代码改动、测试、镜像构建优先在 GitHub 上完成。

## 分支与发布物

| 分支 / 标签 | 用途 |
|---|---|
| `main` | 默认分支，保留 fork 历史（含 2026-12-12 定制），与 `local/custom` 同源不同线 |
| `local/custom` | 本地维护主线：v1.6.17 + 三组定制 + 移植记录 + CI 配置。功能提交都在这里 |
| `local/base` | 纯上游基线 `3db24a1`，供 `tools/sync_upstream.sh --apply` 判断起点，**不要在上面写定制** |
| `local-1.6.17-local.20261218.1` | 本轮发布 tag，构建从此 tag 出发并嵌入完整 `BUILD_SHA` |

上游新增版本时：在 GitHub 上把 `czg86389-hub/muse2api` 作为 `origin` fetch，按 [LOCAL_CUSTOMIZATIONS.md](LOCAL_CUSTOMIZATIONS.md) 的「同步」一节处理冲突，参考 [docs/ports/2026-12-18.md](docs/ports/2026-12-18.md) 的逐处冲突解法；**不要在正在运行的部署目录上升级**。

## GitHub Actions

| 工作流 | 触发 | 作用 |
|---|---|---|
| `.github/workflows/ci.yml` | push 到 main/local/custom/local/base、PR、手动 | 安装 requirements.txt 依赖、逐个 `timeout 60s python <script>` 跑离线回归脚本、检查定制一致性（`tools/check_consistency.py`）。**测试是模块级执行的独立脚本（无 `def test_`），不能用 `pytest tests/` 收集**——会把浏览器脚本一起 import 执行并卡死。CI 先 `apt install ffmpeg`（`test_media_thumbnails` 需要生成测试视频，已在运行容器实测 PASS），再逐个 `timeout 60s python <script>` 跑。browser/CDP、需 argv 参数、需扩展 fixture 的脚本排除；`test_account_proxy_routing` 也排除——它在生产固定依赖环境下用 faulthandler 确认卡在 `app.py` 重试 lease（app.py:251/1500/1560），是 fork 测试与 v1.6.17 账号重试逻辑的既有不匹配（未授权改生产重试行为），本地单独验收。 |
| `.github/workflows/build-image.yml` | 手动（可指定平台与 tag 后缀）；Dockerfile/requirements.lock/version.json 变化时 push | QEMU + Buildx 构建 ARM64/AMD64 镜像，推到 GHCR `ghcr.io/goodbanner/muse2api`，用 GHA 缓存加速，镜像 label 带完整 BUILD_SHA |

镜像拉取（目标机仍需 docker login）：

```bash
echo "$GHCR_PAT" | docker login ghcr.io -u goodbanner --password-stdin
docker pull ghcr.io/goodbanner/muse2api:1.6.17-local.20261218.1
```

部署时用原 compose project、原环境、`/mnt/media/muse2api-data:/app/data` 绑定，仅替换镜像；运行中的容器不受 GitHub 改动影响，回滚用 tag 对应镜像。

## 仍然必须在本地做的事

- 真实 Muse 登录/生成联调（需用户授权与账号凭据）。
- Chromium/CDP 浏览器回归：`tests/test_reference_upload_browser.py`、`tests/test_composer_send_browser.py`、`tests/test_admin_layout.py`。
- 目标机上的容器切换、数据卷与健康检查。
