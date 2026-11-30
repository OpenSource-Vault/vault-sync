# 手动镜像配置

1. 在 OpenSource-Vault 创建独立的空 Private 仓库，命名 mirror-OWNER-REPO；不要使用 Fork 或初始化 README。
2. 在目标仓库 Settings > Actions > General 禁用 Actions，避免运行上游工作流。
3. 仅在需要发布时创建 fine-grained PAT，资源所有者为 OpenSource-Vault，仅授权目标镜像仓库：Contents read/write；Administration read 用于核查 Actions 状态；如需推送包含 workflow 文件的 Git 提交，可能还需要 Workflows write。若组织要求批准，先取得批准。使用短期有效期。
4. 在 vault-sync 的 Settings > Secrets and variables > Actions 添加 Repository secret：VAULT_MIRROR_TOKEN。不要将凭据发给聊天或写入代码。
5. 打开 Actions > Manual protected mirror > Run workflow，source 填 OWNER/REPO，target 填镜像仓库名称。默认 publish=false，只运行测试和克隆，临时数据在任务结束后不会长期保存。
6. 确认有复制权限、目标正确及 Actions 已关闭后，再运行 publish=true。目标若不满足私有、非 Fork、未归档或 Actions 已禁用条件，任务失败关闭。
7. 成功后检查目标分支、标签，克隆目标并运行 git fsck --full。若上游不可访问或发生冲突，检查任务日志，禁止强制覆盖。

注意：手动运行私有仓库 Actions 可能消耗组织额度；先检查额度。无定时任务和自动付费配置。目标仓库创建与 Secret 配置需用户操作。GitHub 远程验收尚未执行。
