# Vault Sync

独立 Git 备份工具。使用 Python 3 与 Git。

本地快照：`python3 scripts/backup.py https://github.com/OWNER/REPO.git /path/to/new-backup`。

远程备份：`python3 scripts/publish.py /path/to/new-backup https://github.com/OpenSource-Vault/mirror-OWNER-REPO.git`。目标需预先创建为空私有仓库并关闭 Actions，使用本地 Git 凭据。仅推送分支与标签，不强制覆盖或删除。冲突时停止。Git LFS、Release 附件及 Wiki 尚未覆盖。

仅备份有权复制的项目。开发日记见 `docs/DEVELOPMENT.md`。
