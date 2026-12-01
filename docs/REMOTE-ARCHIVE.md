# 持久化 Release 归档（v0.9.0-dev）

通过 vault-sync 的 Private Release archive 手动工作流将公开上游 Release 元数据与附件保存到已经正式备份的独立私有镜像。使用现有 VAULT_MIRROR_TOKEN；不需要 R2、额外 Token、也不使用 Actions artifact 作为长期存储。先确认有权复制，检查组织额度及 GitHub 使用政策。

填写 source（小写 owner/repo）、target（RepoVault 确定性镜像名称），publish 默认 false（只下载校验）。确认需要持久化时才勾选 true。每次最多 512 MiB 附件、99 个附件、8 MiB 清单；超限失败，不会静默截断。无上游 Release 时明确报告 no_releases，不生成空归档。先建草稿并上传 manifest.json 与数字编号 asset-*.bin，校验服务器 SHA-256、大小和数量后发布为非 latest 的 prerelease。标记为 repovault-archive-RUN_ID-ATTEMPT 的额外标签属于归档，不是上游标签；监控会将其视为仅镜像保留引用。不会覆盖旧快照或删除失败草稿。失败后检查目标 Releases 草稿及工作流日志，不盲目重试。GitHub Release 不是不可变存储保障；拥有写权限的人仍可能修改或删除，长期应另有独立备份。未实现远端跨快照去重；本地 archive.py 支持内容去重。

## 恢复

在已认证的可信本地环境下载指定归档 Release 的 manifest.json 与所有 asset-*.bin 到新目录，再运行：

```sh
python3 scripts/remote_archive.py restore /path/to/download /path/to/new-restore
python3 scripts/releases.py verify /path/to/new-restore
```

文件名映射、上游版本和原始元数据保存在 manifest.json；恢复不使用不可信的原始文件名写盘，不执行附件。

## Git LFS

```sh
python3 scripts/lfs_inventory.py /path/to/local-git-mirror
python3 scripts/lfs_inventory.py /path/to/local-git-mirror --objects /path/to/lfs/objects
```

需安装 Git LFS。清点可见 Git 引用及历史中的 LFS 指针，校验已经下载的实际对象 SHA-256，明确报告缺失/损坏；不自动 fetch/upload，不保证已丢失引用的对象能发现。真实 LFS 对象持久化及远程恢复尚未完成，需先选择存储和流量预算。普通 Git 镜像只保存 LFS 指针。真实 Release 上传与下载恢复也仍待验收。

### 已下载 LFS 对象的离线归档与恢复

在可信本地文件系统中运行（需支持硬链接）：

```sh
python3 scripts/lfs_archive.py backup /path/to/local-git-mirror /path/to/lfs/objects /path/to/new-lfs-archive
python3 scripts/lfs_archive.py restore /path/to/new-lfs-archive /path/to/new-lfs-objects
```

默认总预算 512 MiB，缺少或损坏任意对象则失败，不生成完整清单。恢复只写入新目录，校验 SHA-256，用户自行将已验证对象导入可信 Git LFS 环境。此功能不下载或上传 LFS 对象，也未完成远端存储验收。

### 按版本或附件分批归档

真实 run 46355060323 在下载阶段因累计附件超出 512 MiB 失败，未执行上传。新增可选 release_id 和 asset_id；支持按发行版本或单个附件选择，清单记录 scope，部分归档不冒充完整历史。单文件超过预算仍拒绝。旧失败记录保留，不自动重试。

## 逐版本批量归档
不指定 release_id/asset_id 时改为逐版本处理，每个版本独立发布；超过512 MiB或99附件的版本拆成单附件快照，单文件超限仍记录失败。每次最多20版本、总尝试下载预算4 GiB、60分钟；可在 batch_ids 选择一组版本ID。最终发布独立批次索引，manifest.json 记录各版本、附件、链接与失败项。部分失败工作流返回失败但不删除已完成快照；若中断未生成索引，仍可在目标 Releases 找到已完成的分批快照。重复执行会生成新快照，先检查已有结果。真实上传尚待验收。

全部模式允许最多100个版本，显式选择组最多20个；总下载尝试预算4 GiB、单快照512 MiB及60分钟保持不变。达到预算后相应附件记录失败，需人工选择剩余版本另起任务。超过100个版本必须按页选择。

## v1.0.0 断点续备候选
批次发布前读取固定私有镜像的已发布归档，验证 manifest.json 的真实 SHA-256、来源、发行/附件ID、大小和 GitHub 远端附件 digest。当前上游 digest 相同可跳过下载及上传；没有上游 digest 时先下载并哈希，匹配才跳过上传。已保存部分拆成逐附件处理；元数据变化不等于附件字节变化，覆盖范围标为 asset_bytes。空附件版本仍独立保存。无效/草稿不视为成功，网络异常不视为缺失。远端清单最多500个 release，超限拒绝自动续备。批次结果新增 reused 状态、逐附件 evidence、inventory_version；供后续 Index 接入。单附件旧工作流尚未接入去重；不自动重跑，不保证跨仓库去重或远端字节重新下载核验。真实运行待验收。


## 独立发行附件恢复验收
手动运行 [release-recovery.yml](https://github.com/OpenSource-Vault/vault-sync/actions/workflows/release-recovery.yml)，输入规范 source、确定性私有 target 和实际包含文件的已发布 archive tag。先验证私有身份，读取清单与摘要，限制每个快照512 MiB及清单8 MiB，下载全部附件到临时目录，检查真实 SHA-256、恢复并重新核验所有文件及远端元数据。批次索引、草稿、无附件不算成功。仅只读目标，不联系上游、不执行下载内容、不推送、不持久化恢复副本；需真实运行通过后才能确认恢复。测试和工作流已提交，尚未触发真实任务。


单附件与指定单版统一进入批次执行器，按确切发行/附件 ID 核验复用；保留根批次索引及子快照。只有被选附件参与覆盖范围，未选附件不计入成功。旧直接工作流的历史不改动。


## v1.2.6 original filenames (candidate, opt-in)

New single-release archives may use the safe exact upstream filename when `original_names` is explicitly enabled. The manifest records `archive_name` equal to `asset.name`; identity remains release ID, asset ID, size and SHA-256. Unsafe, reserved, duplicate or non-ASCII names use the legacy ID `.bin` fallback. Legacy archives are read without changes; named and legacy copies are both eligible for verified reuse and independent recovery. The writer defaults off until compatible RepoVault readers are deployed and real acceptance is authorized. Existing releases are never renamed or reuploaded merely for naming.
