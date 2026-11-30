<div align="center">

# Vault Sync

**独立镜像 · 历史快照 · 发行资源备份**

尽可能保留有权备份的开源项目，即使其上游不再可访问。

`Python` · `Git` · `SHA-256` · `GitHub Actions`

[核心功能](#核心功能) · [使用教程](#使用教程) · [开发状态](#开发状态) · [开发日记](docs/DEVELOPMENT.md)

</div>

> **当前状态：开发预览。** 本地工具与手动工作流已编写；远程镜像、真实发行下载及永久云端备份尚未验收。

## 核心功能

| 功能 | 说明 |
| :-- | :-- |
| Git 镜像 | 镜像克隆及 Git 完整性检查 |
| 安全推送 | 原子、非强制推送分支和标签，不主动删除目标引用 |
| 本地恢复 | 从独立快照恢复，禁止覆盖已有目录 |
| 上游检测 | 区分可访问、不可访问及检查失败 |
| Release 备份 | 公开发行信息、附件与 SHA-256 清单 |
| 内容归档 | 按文件内容去重，保留各历史清单，离线恢复 |
| 手动工作流 | 默认仅验证和克隆；正式发布须显式选择 |

## 备份流程

```mermaid
flowchart TD
  A["原始仓库"] --> B["本地 Git 镜像与 fsck"]
  B --> C["非强制推送分支与标签"]
  C --> D["独立私有镜像"]
  A --> E["Release 元数据与附件"]
  E --> F["SHA-256 校验"]
  F --> G["持久本地归档"]
  G --> H["离线恢复"]
```

## 使用教程

环境：Python 3.8+、Git，归档使用支持硬链接的可信持久文件系统。

### 1. Git 镜像

```bash
python3 scripts/backup.py https://github.com/OWNER/REPO.git /path/to/new-snapshot
python3 scripts/publish.py /path/to/new-snapshot https://github.com/OpenSource-Vault/mirror-OWNER-REPO.git
```

先创建独立空私有目标仓库并关闭其 Actions；不要使用 Fork 作为目标。使用 Git 安全凭据，不将 Token 写入 URL。

### 2. 发行文件备份

```bash
python3 scripts/releases.py backup OWNER/REPO /path/to/new-release
python3 scripts/releases.py verify /path/to/new-release
```

默认附件总预算 512 MiB，可通过 --max-bytes 调整。当前仅支持公开上游。

### 3. 历史归档和离线恢复

```bash
python3 scripts/archive.py ingest /path/to/new-release /path/to/vault project-v1
python3 scripts/archive.py restore /path/to/vault project-v1 /path/to/restored
```

整个 objects 与 snapshots 目录必须一起保留。

### 4. GitHub Actions

参考 [手动镜像配置](docs/MANUAL-MIRROR.md)。工作流默认 publish=false，不推送。跨仓库凭据必须单独配置；运行前检查组织额度。

## 开发状态

| 数据 | 当前覆盖情况 |
| :-- | :-- |
| Git 分支与标签 | 候选代码已实现 |
| Git 历史 | 保存可达历史；非强制推送 |
| Release 及附件 | 本地候选工具 |
| Git LFS 实际对象 | 尚未实现 |
| Wiki / Issues / PR | 尚未实现 |
| 永久云端附件存储 | 尚未实现 |
| 定时自动同步 | 尚未启用 |

普通 Git 镜像不是全部 GitHub 数据的完整备份。Runner 临时文件不是永久存储；不可访问也不一定意味着上游已删除。

## 测试与文档

```bash
python3 -m unittest discover -s tests -v
```

[自动化安全规范](docs/AUTOMATION.md) · [发行备份](docs/RELEASE-BACKUP.md) · [本地归档](docs/ARCHIVE.md) · [开发日记](docs/DEVELOPMENT.md)

## 相关项目

[RepoVault](https://github.com/OpenSource-Vault/repovault) — 管理入口 · [OpenSource Index](https://github.com/OpenSource-Vault/opensource-index) — 计划中的独立业务档案与恢复索引（v1.0.0 接入，尚未同步）。

仅备份有权复制的资源，保留原作者与许可证，不运行上游代码，不擅自启用付费服务。

## v0.9.0-dev 持久化发行归档

新增 [私有 Release 归档](docs/REMOTE-ARCHIVE.md) 工作流、草稿上传与服务器 SHA-256 校验、离线恢复、Git LFS 本地对象清点与哈希核验。真实远程附件上传和恢复尚未验收；LFS 云端传输未开启。v0.7.0 正式 Git 镜像已真实验收。


## v1.0.0 与 OpenSource Index 协作

Vault Sync 保持 Git 对象与实际发行附件的执行和持久保存职责；不将文件实体或凭据复制到 Index。后续输出可验证的版本、附件身份、SHA-256、目标地址和核验状态，供 RepoVault 建立独立档案关联。任务成功不自动等同于单个附件已保存，未知或部分完成须分别记录。接入计划见 [统一设计](https://github.com/OpenSource-Vault/repovault/blob/main/docs/INDEX-INTEGRATION.md)，尚未实现。


## 独立发行附件恢复验收
手动运行 [release-recovery.yml](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/release-recovery.yml)，输入规范 source、确定性私有 target 和实际包含文件的已发布 archive tag。先验证私有身份，读取清单与摘要，限制每个快照512 MiB及清单8 MiB，下载全部附件到临时目录，检查真实 SHA-256、恢复并重新核验所有文件及远端元数据。批次索引、草稿、无附件不算成功。仅只读目标，不联系上游、不执行下载内容、不推送、不持久化恢复副本；需真实运行通过后才能确认恢复。测试和工作流已提交，尚未触发真实任务。


## v1.0.0 发布候选收尾（2026-11-30）
已具备独立 Git 恢复及发行附件逐字节恢复工作流，历史正式推送成功，发行批次部分归档；最新 Python 完整测试、真实续备及两种恢复仍待执行。
以 [统一验收报告](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FINAL-ACCEPTANCE.md) 为当前状态；此前各阶段说明为历史记录。未触发真实任务、扩权或付费，保留正式版验收门槛。
