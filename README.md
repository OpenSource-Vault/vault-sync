<div align="center">

> 最终封存与恢复开发以 [统一交接指南](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FINAL-HANDOVER-2.0.md) 为准；下面保留历史说明，不代表全部验收。


<img src="docs/assets/vault-sync-banner.svg" width="100%" alt="Vault Sync — 独立镜像与核验归档">

# Vault Sync · 独立备份执行器

**让源码历史与发行文件拥有独立于原始仓库的私有副本。**

![Python](https://img.shields.io/badge/Python-3.8%2B-4676a5?style=flat-square)
![Git](https://img.shields.io/badge/Git-non--force-526d60?style=flat-square)
![Integrity](https://img.shields.io/badge/integrity-SHA--256-526d60?style=flat-square)

[管理网站](https://repovault.abyssinian-pulsar.workers.dev/) · [镜像任务](.github/workflows/manual-mirror.yml) · [发行归档](.github/workflows/release-archive.yml) · [核心验收](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FINAL-ACCEPTANCE.md) · [最新综合验收 PR](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-1.2.5.md)

</div>

## 项目定位

Vault Sync 是 OpenSource-Vault 的执行层：RepoVault 管理资源、任务与权限，本仓库在 GitHub Actions 或可信本地环境中执行 Git 克隆、非强制推送、发行附件归档及恢复验证；OpenSource Index 保存业务档案和核验证据，不存放文件实体。

> **v1.0.0 协同执行器。** 实际 Git 增量同步、独立 Git 恢复、一个真实发行附件恢复、已有附件只读复用均已通过；37 项 Python 测试全部通过。历史发行批次仍有未完成附件，不能据此认定所有项目已完整备份。

## 备份架构

```mermaid
flowchart LR
  A["RepoVault"] --> B["Vault Sync / Actions"]
  C["公开上游"] --> B
  B --> D["独立私有 Git 镜像"]
  B --> E["私有 Release 附件与清单"]
  D --> F["只读独立恢复"]
  E --> F
  E --> G["RepoVault 核验证据"]
  G --> H["OpenSource Index"]
```

## 核心能力

| 模块 | 实现 |
| --- | --- |
| Git 镜像 | 镜像克隆、fsck、分支标签及可达历史 |
| 正式同步 | 原子非强制推送，不主动删除目标独有引用 |
| 发行归档 | 按全部、最新、指定版本或附件下载、校验、持久保存 |
| 内容复用 | 核对远端真实 manifest、附件 ID、大小、SHA-256；无上游摘要时先下载哈希 |
| 失败隔离 | 部分完成保留；限流停止继续请求；草稿不算保存确认 |
| 本地归档 | 内容寻址、独立清单与离线恢复 |
| 恢复验证 | 从私有镜像再克隆、或实际下载归档并逐字节校验 |
| LFS | 本地清点与对象校验工具；远端 LFS 传输未启用 |

## GitHub Actions

| 工作流 | 用途 | 写入行为 |
| --- | --- | --- |
| [manual-mirror](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/manual-mirror.yml) | 克隆验证与正式镜像 | 默认只验证；publish=true 才推送 |
| [release-archive](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/release-archive.yml) | 发行归档、分批、按附件续备 | 需显式 publish=true |
| [recovery-check](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/recovery-check.yml) | 私有 Git 镜像恢复验证 | 只读 |
| [release-recovery](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/release-recovery.yml) | 私有附件逐字节下载恢复 | 只读 |

网站优先发起任务，以 request_id 对账。手动运行须填写规范小写 source=owner/repo 和确切 target。目标命名为 `mirror-<截断后的作者-项目>-<SHA256前16位>`，需独立私有、非 Fork、正确来源描述并关闭目标 Actions。不得强推或复用无关仓库。

### 发行范围及限制

| 范围 | 限制 |
| --- | --- |
| 全部发行版 | 最多 100 版 |
| 指定版本 | 每批最多 20 版 |
| 指定附件 | 只处理选中附件；仍核验复用 |
| 每快照 | 512 MiB、最多99附件；超限版本按附件拆分 |
| 每批 | 4 GiB 尝试下载预算、60分钟；单文件超过512 MiB不支持 |

已核验相同附件可复用；草稿和错误不视为成功。批次索引描述范围与结果，不代表全量保存。远端自动目录最多500个 Release，超限需人工核对。重新运行前检查免费额度。

## 本地使用

Python 3.8+、Git；远端命令另需已认证 GitHub CLI。不要把令牌写入命令 URL 或日志。

```bash
python3 -m unittest discover -s tests -v
python3 scripts/backup.py https://github.com/OWNER/REPO.git /path/to/new-snapshot
python3 scripts/releases.py backup OWNER/REPO /path/to/new-release
python3 scripts/releases.py verify /path/to/new-release
python3 scripts/archive.py ingest /path/to/new-release /path/to/vault project-v1
python3 scripts/archive.py restore /path/to/vault project-v1 /path/to/restored
```

本地归档需要可信、支持硬链接的持久文件系统。保留 objects 和 snapshots；Runner 临时目录不是持久备份。

## 恢复与安全

代码恢复工作流从私有镜像克隆，检查对象和分支标签，再进行隔离本地克隆；发行恢复工作流需实际包含附件的已发布归档 tag（不是批次索引），下载并核验每个实际文件，在临时目录重建，不执行文件、不连接上游、不推送。真实结果以对应运行日志为准。

`VAULT_MIRROR_TOKEN` 是现有 Actions Secret；只在需要授权目标时使用。不要分享值。只备份有权复制的资源，保留许可证。Git 镜像不包含 Issues、PR、Wiki 和实际 LFS 对象；SHA-256 不是加密或签名。

## 工程目录

```text
vault-sync/
├── .github/workflows/   # 镜像、发行归档、恢复
├── scripts/
│   ├── backup.py / publish.py
│   ├── releases.py / release_batch.py
│   ├── archive_catalog.py / remote_archive.py
│   ├── release_recovery.py
│   ├── archive.py / restore.py
│   └── lfs_inventory.py / lfs_archive.py
├── tests/
└── docs/
```

## 实际验收与文档

已确认 [增量推送 run 46410895692](https://github.com/OpenSource-Vault/vault-sync/actions/runs/46410895692)（36项 Python 测试通过），[历史归档 run 46369035805](https://github.com/OpenSource-Vault/vault-sync/actions/runs/46369035805) 部分成功。[真实恢复 run 46412281319](https://github.com/OpenSource-Vault/vault-sync/actions/runs/46412281319) 与 [实际附件复用 run 46412917489](https://github.com/OpenSource-Vault/vault-sync/actions/runs/46412917489) 均成功。最新 37 项测试通过；复用检查只读、未实际写入新索引或上传缺失附件。最终状态以 [统一验收报告](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FINAL-ACCEPTANCE.md) 为准。

| 文档 | 内容 |
| --- | --- |
| [MANUAL-MIRROR](docs/MANUAL-MIRROR.md) | 镜像配置 |
| [AUTOMATION](docs/AUTOMATION.md) | 自动化安全 |
| [RELEASE-BACKUP](docs/RELEASE-BACKUP.md) | 发行文件备份 |
| [ARCHIVE](docs/ARCHIVE.md) | 本地历史归档 |
| [REMOTE-ARCHIVE](docs/REMOTE-ARCHIVE.md) | 私有 Release、复用与恢复 |
| [DEVELOPMENT](docs/DEVELOPMENT.md) | 独立开发日记 |

---

[RepoVault](https://github.com/OpenSource-Vault/repovault) · [OpenSource Index](https://github.com/OpenSource-Vault/opensource-index) · [OpenSource-Vault](https://github.com/OpenSource-Vault)


## 与 RepoVault v1.2 系列协同

管理端新增批量串行备份、队列控制、周期检查及最近成功归档核验（PR #9–#12 已合并）。Vault Sync 继续负责真实 Git 推送、发行附件下载、SHA-256 复用与独立恢复；不需更换执行器或扩大 Token 权限。自动补备最多核验最近批次的8个关联归档，不保证全部历史版本覆盖。已确认失败可保留证据并由管理端安全跳过；不确定请求不得重新派发。真实补备与完整覆盖仍需单独验证，执行器本次仅更新文档，未改变版本或触发工作流。[综合验收候选](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-1.2.5.md)。


## 本轮开发冻结

后续以 RepoVault 的 [最终开发计划](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FUTURE-PLAN.md) 为准。本仓库保持现有职责、数据及授权，暂不启动新功能。正式发行状态以 [RepoVault Releases](https://github.com/OpenSource-Vault/repovault/releases) 实际记录为准。


## v1.3.1 · 管理端项目索引协同

RepoVault [PR #26](https://github.com/OpenSource-Vault/repovault/pull/26) 使用现有成功任务记录生成分类目录、镜像与 Releases 入口及归档时间；目录不是文件覆盖率或实时可恢复证明。Vault Sync 的实际 Git/附件核验、执行器、权限、队列和调度均不变。此次只更新协同文档，不派发备份或发布执行器版本。详见 [管理端验收报告](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-1.3.1.md)。


## v1.4 / v1.5 联合候选 · 执行权限边界

[RepoVault PR #28](https://github.com/OpenSource-Vault/repovault/pull/28) 增加 AI 公开资料整理及独立私人知识库。AI 草稿和知识库不调用 Vault Sync，不调整备份授权、额度、调度、远端写入或执行器；原 Git 与发行附件恢复核验机制保持不变。用户确认的分类标签不改变保存方式或任务状态。详见管理端 [验收报告](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-1.5.0.md)。


## v1.6.0 · 独立恢复运行证据

手工恢复工作流运行标题绑定恢复类型、原项目、私有镜像及发行归档 tag。RepoVault 可按运行 ID 核对 main 的准确工作流、项目范围、运行尝试及成功步骤；旧标题运行仍通过原日志人工核实。历史成功不是当前完整覆盖证明。恢复脚本、512 MiB 限制、私有身份检查、工作流权限与手工触发保持不变。不启用自动恢复、不新增凭据或付费服务。


## v1.7.0 · iOS 协同与长期验收

管理端 iOS RC2 已发布，RC3 为收尾候选；原生 App 不持有执行器 Token，不直接触发工作流，不改变授权、定时任务、额度及恢复门槛。退出 App 不停止已授权的服务器任务。真实续备、字节恢复及 LFS 边界依然分别核验，不以客户端编译成功代替。统一路线图及验收：[FUTURE-PLAN](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FUTURE-PLAN.md)、[iOS 验收](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-1.7.0.md)。


## v1.8 / v1.9 联合维护候选

管理端只读维护报告汇总现有任务与额度、工作流读取；不触发工作流、不推送、不恢复，不把本地成功记录当作实际 Git/发行附件字节恢复。原执行器、权限、任务及调度不变；隔离恢复需单独授权和运行 ID 证据。[维护合同](https://github.com/OpenSource-Vault/repovault/blob/main/docs/MAINTENANCE-1.9.md)。


## v2.0 最终封存

统一交接与恢复开发入口：[RepoVault 最终交接](https://github.com/OpenSource-Vault/repovault/blob/main/docs/FINAL-HANDOVER-2.0.md)、[当前验收](https://github.com/OpenSource-Vault/repovault/blob/main/docs/ACCEPTANCE-2.0.0.md)。42 项回归通过；现有执行器、工作流、权限及任务保持。历史恢复抽样与当前实际恢复证据分离，不自动派发恢复、不扩大权限；私有目标身份、Git refs、发行文件字节、既有容量及 LFS 边界必须遵循原工作流。暂停新增功能，已授权任务继续运行。
