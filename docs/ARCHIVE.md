# 本地内容寻址归档

在可信、持久且支持硬链接的本地文件系统中，保存 Release 快照的 manifest.json 与附件对象。无需安装第三方 Python 依赖。

```sh
python3 scripts/archive.py ingest /path/to/release-snapshot /path/to/vault project-v1
python3 scripts/archive.py restore /path/to/vault project-v1 /path/to/new-restore
python3 scripts/releases.py verify /path/to/new-restore
```

相同 SHA-256 内容仅存一份，多个快照各自保留清单。导入与恢复均校验文件大小和哈希；拒绝覆盖已有清单、目录和损坏对象。不会主动删除历史数据。失败导入可能留下未引用对象；当前不自动清理。归档目录必须由可信用户独占管理，不支持不可信并发修改、网络文件系统或对象存储直接挂载。请备份整个 objects 与 snapshots 目录。此工具实现本地存储去重，不减少前置 Release 下载流量，不是云端持久存储。Git LFS 尚未实现与验收。

测试：python3 -m unittest discover -s tests -v
