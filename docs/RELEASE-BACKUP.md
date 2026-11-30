# Release 备份

仅支持有权复制的公开 GitHub 仓库。Python 3.8+，无需第三方依赖。

```sh
python3 scripts/releases.py backup OWNER/REPO /path/to/new-release-snapshot
python3 scripts/releases.py verify /path/to/new-release-snapshot
python3 scripts/releases.py backup OWNER/REPO /path/to/another-snapshot --max-bytes 1073741824
python3 -m unittest discover -s tests -v
```

附件默认总预算 512 MiB。目录必须不存在。按 Release ID 和 Asset ID 存储附件，原始名称、大小、SHA-256、发行说明和 API 元数据在 manifest.json。仅允许指定 GitHub HTTPS 主机及受限重定向，不执行任何附件。下载长度与上游 SHA-256（如提供）不符时失败。失败目录可能残留部分文件；不得视为有效快照。verify 仅校验清单列出的附件，不验证清单真实性或上游发布者身份。

当前仅本地存储，不包含 Git LFS、自动去重、增量同步、自动发布、私有上游认证或永久云端存储。GitHub Actions 临时目录不是长期备份。未测试真实 GitHub 网络下载；六项模拟单元测试通过。需将快照保存在持久存储，并另行备份清单。
