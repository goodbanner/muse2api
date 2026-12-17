# 本地维护分支

适用：Linux ARM64、CPython 3.11 的私有 muse2api 部署。上游来源仍为 `https://github.com/czg86389-hub/muse2api.git`。不要向上游推送本机部署配置或凭据。

## 分支与职责

- `local/base` 只指向已确认的纯上游提交。
- `local/custom` 保留 P1 标记与用户指定的图片用途、P2 请求时长文案、P3 参考身份/处理状态/稳定检查。构建锁、版本和维护工具使用额外单一职责提交；没有“必须恰好三个提交”的限制。
- `archive-custom-20261212` 保存原基线与原始定制；release tag 和 backup tag 创建后不移动。
- `origin/main` 仅作 fetch 来源。构建从已核对的本地 release tag 出发，并嵌入完整 `BUILD_SHA`。

只提交明确列出的源码与测试。`.env`、机器 compose override、账号/Cookie/Key、任务和媒体不进 Git；不要对脏部署使用 `git add -A`、相对 reflog reset 或未经审查的 UI 源码更新。

## 上传不变量

初始 composer 清理后必须为空。按 `reference_N` 身份逐份上传，每一步先前所有卡片必须仍在、无 Processing/失败/冲突/重复/意外编号，并稳定 0.6 秒。只有从未出现过新卡片时才可在 8 秒后重传一次；出现过无名 Processing 卡片也不重传。最后再次核对全部引用。

上传预算取原生成 deadline 与 `max(30, 15*N)` 秒预算的较早值；状态读取返回后过期不得确认成功或继续重传。既有 CDP I/O 自身超时仍可能使墙钟等待越过该时刻。本次没有重写共享 CDP 层，也不承诺强中止正在进行的 I/O。

`_REFERENCE_STATE_JS` 是上传通过的唯一状态源。`_ATTACHED_COUNT_JS` 仅保留 composer 未发送内容检测等合法职责，不加入第二个上传通过判据。React 内部丢图机理未隔离证明，禁止把假说写成根因结论。

多图用途由提示词决定，不默认第一张首帧；旧版单图字段继续表示首帧参考。`duration` 仅写入请求文案，实际成片时长由 Muse 上游决定。

## 同步

先在独立候选目录 fetch 并阅读上游差异；不要在正在运行的部署目录上尝试升级。

```bash
git fetch origin main --tags
bash tools/sync_upstream.sh --check <40位上游SHA>
bash tools/sync_upstream.sh --apply <同一40位上游SHA>
```

脚本拒绝脏工作区、错误分支、进行中的 Git 操作、非上游历史或非前进目标。它先保留不可变 backup tag，再在候选分支重放补丁；成功后更新 `local/base`。它不构建或启动任何容器。

冲突时 `local/base` 不变。可 `git rebase --abort` 精确回到原工作分支；若选择解决并 `git rebase --continue`，需确认目标是 HEAD 祖先，再使用脚本输出的确切旧基线与目标，执行受旧值保护的 `git update-ref refs/heads/local/base <目标SHA> <旧基线SHA>`。之后重跑只读 check 和相关回归。不能用 `--strategy=ours` 跳过定制审查。

## 构建与回滚

Dockerfile 固定基础 digest，requirements.lock 固定 26 个当前运行依赖和 Linux ARM64/Python3.11 wheel 哈希；requirements.txt 保留上游开发声明。apt 源仍可移动，因此这不是整镜像字节可复现。其他平台必须独立生成和验证自己的 wheel 锁，不能直接套用此平台锁。

镜像中启用 `MUSE2API_MANAGED_DEPLOYMENT=1`，拒绝管理页面内的源码升级。后续更新走上述分支、测试、审查、版本/tag、镜像构建流程。编译优先用户授权的私有 GitHub Actions；本轮未触发 CI 或本机构建。

部署时保留原 compose project、原环境及 `/mnt/media/muse2api-data:/app/data` 绑定，仅覆盖明确的候选 image。禁止从候选的空 `./data` 启动。审批前应准备唯一 image 名、完整 SHA、旧 image ID/导出文件校验和、源码 bundle、原配置安全备份和 HTML 备份。

回滚使用清单记录的确切旧镜像与原配置/数据绑定重新创建服务，不通过重写源码或恢复旧任务数据代替镜像回滚。构建、容器替换和真实生成仍待用户单独确认。

## 验证边界

相关入口：

```bash
python tests/test_reference_identity.py
python tests/test_reference_media.py
python tests/test_reference_media_hardening.py
python tests/test_reference_limits.py
python tests/test_ref_image_safety.py
python tests/test_video_content_endpoint.py
python tests/test_video_content_auth.py
python tests/test_anthropic_messages.py
python tests/test_media_delete.py
python tests/test_version_reporting.py
python tests/test_reference_upload_browser.py
python tests/test_media_selection.py
python tests/test_local_sync.py
```

浏览器脚本使用独立 profile 和随机 CDP 端口；测试不连接生产 CDP、不触发真实 Muse 生成。实际网页和真实多参考生成、Via 真机下载、镜像构建启动及画布渠道仍须各自验收。API content 鉴权要从前端 fetch 携带 Bearer 后转 Blob，不能直接生成带 Key 的裸链接。

## 2026-12-18 同步补充（v1.6.17）
- 已同步至上游 v1.6.17（`3db24a1`），结果 HEAD `fb9da47`，version `1.6.17-local.20261218.1`。详细冲突处理、测试对齐与新增 chat-deadline 适配见 [docs/ports/2026-12-18.md](docs/ports/2026-12-18.md)，下次同步前先读它。
- v1.6.17 新增 chat 看图路径须带 deadline：`_attach_images(refs, deadline=chat_deadline)`；上游若重排该调用点须重新核对。
- 上游测试断言中 legend 为三写法并列、时长文案为「视频总时长必须精确为 N 秒」、chat attach 调用新增 deadline 关键字，已按本地定制修正，勿回退。
- **接手待办**：`local/base` 仍停在 `ba547d04`（未随本轮前移到 `3db24a1`），本轮也未打 release tag、未推送 fork。下次 `sync_upstream.sh --apply` 前先按移植记录修正 local/base，否则会重复 rebase 上游历史。
