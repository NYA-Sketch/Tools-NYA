# 批量重命名助手 v1.0.1

安全、可预览、可撤销的 Windows 批量重命名桌面工具。改名前先看预览，改坏了可以撤销。

## 下载

| 文件 | 说明 |
| --- | --- |
| `BatchRenamer-v1.0.1-windows-x64.zip` | **推荐**。Windows 10/11 64 位绿色版，完整解压后双击文件夹里的 `BatchRenamer.exe`，无需安装 Python |
| `batch-renamer-v1.0.1-source.zip` | 完整源码、测试、文档与构建脚本 |
| `SHA256SUMS.txt` | 上述文件的 SHA-256 校验值 |

> 请把 zip **完整解压**，并保留整个文件夹（包括同目录的 `_internal` 文件夹），不要只复制 `BatchRenamer.exe`。

系统要求：Windows 10/11 64 位。当前 exe 未做代码签名，首次运行若出现 SmartScreen 提示，请点击“更多信息 → 仍要运行”。

校验下载文件（PowerShell）：

```powershell
Get-FileHash .\BatchRenamer-v1.0.1-windows-x64.zip -Algorithm SHA256
```

将输出与 `SHA256SUMS.txt` 中对应行比较即可。

## 功能亮点

- 实时预览原文件名、新文件名与状态；冲突时禁用执行。
- 查找与替换：支持普通文本或正则，区分/忽略大小写。
- 命名模板：`{name}`、`{ext}`、`{n}`、`{date}`、`{parent}`，支持 `{n:04d}`。
- 序号控制：起始序号、步长、补零位数，按列表顺序分配。
- 文件夹添加：可选递归子文件夹，自动跳过隐藏目录、`node_modules`、`venv`、`env`、`__pycache__`。
- 两阶段安全执行：支持互换、链式、循环改名以及仅修改大小写。
- 冲突检测、失败自动回滚、最近 20 个批次的持久化撤销。
- 不联网、无遥测、不读取文件内容。

## 使用方法

1. 将 zip **完整解压**到一个有写入权限的文件夹，例如 `D:\Tools\BatchRenamer-v1.0.1-windows-x64`。
2. 双击文件夹内的 `BatchRenamer.exe`。首次运行遇到 SmartScreen 时选择“更多信息 → 仍要运行”。
3. 点击“添加文件”或“添加文件夹”，设置规则，核对预览后点击“开始重命名”。
4. 成功后可在窗口底部点击“撤销上次重命名”。撤销历史通常位于 `%LOCALAPPDATA%\BatchRenamer\history.json`；不可写时会自动保存到其他可写位置。

## 安全说明

- 仅处理同一文件夹内的普通文件，不重命名文件夹。
- “开始重命名”前会显示确认框；有冲突或错误时按钮不可用。
- 重要文件请先备份；自动回滚不能替代备份，也不保证断电或强制结束进程时的原子性。
- 当前 exe 未签名，Windows 可能提示未知发布者；也可以从源码运行或自行构建。

## 质量验证

- 自动化测试覆盖规则解析、冲突规划、事务回滚、撤销历史、文件夹扫描、源码与发布包结构以及图形界面流程：本机构建时 151 项通过、1 项因当前环境不支持创建符号链接而跳过。
- 已通过 Ruff 静态检查，并在 PyCharm 2025.2 中配置虚拟环境并启动验证。
- 本 Release 的附件来自 `v1.0.1` 标签对应的提交。

## 从源码运行

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

详细规则、示例、常见问题和开发说明请查看仓库 README。使用 MIT License。
