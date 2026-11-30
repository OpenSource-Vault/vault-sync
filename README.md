# Vault Sync

OpenSource-Vault 的独立 Git 镜像与恢复工具。

## 当前能力
- 完整 Git 镜像克隆及 fsck 检查。
- 非强制、原子推送分支及标签，不删除目标已有引用。
- 本地快照恢复，拒绝覆盖已有目录。
- GitHub Actions 手动镜像工作流，默认仅克隆和检查，不发布。

## 本地运行
```sh
python3 -m unittest discover -s tests -v
python3 scripts/sync.py https://github.com/OWNER/REPO.git https://github.com/OpenSource-Vault/mirror-OWNER-REPO.git /path/to/snapshots
```
目标必须是有权写入的独立私有仓库，并关闭 Actions。仅备份有权复制的项目。使用 Git 凭据，不在 URL 内写 token。

## 云端运行
参考 [手动镜像配置](docs/MANUAL-MIRROR.md)。尚未实际运行 GitHub 远程验收，未启用定时任务。

## 范围
远程镜像仅推送分支和标签；不自动备份 Releases（可用独立本地工具）、LFS 实际对象、Wiki、Issue、PR 或被改写后不再可达的对象。Runner 本地临时快照并非永久存储。开发日记见 docs/DEVELOPMENT.md。

## 发行附件备份

新增 `scripts/releases.py`，支持公开 Release 元数据、附件及 SHA-256 清单的本地备份和校验。详见 [Release 备份](docs/RELEASE-BACKUP.md)。尚未接入持久云端存储。

## 本地历史归档与去重

使用 `scripts/archive.py` 将 Release 快照导入内容寻址归档，相同 SHA-256 文件仅保留一份，独立清单保留各版本，支持离线恢复。详见 [本地归档](docs/ARCHIVE.md)。要求持久、可信且支持硬链接的本地文件系统；尚未接入云端存储。
