<div align="center">

<img src="assets/app.png" width="112" alt="批量重命名助手图标">

# 批量重命名助手 · Batch Renamer

**安全预览 · 冲突检测 · 一键撤销**

一个用 Python + Tkinter 编写、面向 Windows 的批量重命名桌面工具。改名前先看预览，改坏了可以撤销。

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Version](https://img.shields.io/badge/version-1.0.1-F59E0B)
![License](https://img.shields.io/badge/license-MIT-22C55E)

[功能亮点](#功能亮点) · [下载使用](#下载与使用) · [命名规则](#命名规则详解) · [安全机制](#安全机制) · [开发打包](#开发与打包)

</div>

![批量重命名助手主界面](docs/screenshots/preview.png)

## 功能亮点

- **实时预览**：每次修改规则都立即重新计算新名称；绿色表示待重命名，灰色表示不变，橙色表示冲突，红色表示错误。
- **灵活的命名规则**：查找/替换（字面量或正则）、大小写控制、命名模板、起始序号、步长、补零位数。
- **真正的冲突保护**：提前拦截重名、覆盖、Windows 非法字符、保留设备名等问题；只要有一项冲突，就不会执行任何重命名。
- **两阶段安全执行**：先改为临时名称，再写入最终名称，因此文件互换、循环改名、仅修改大小写都能正常完成。
- **失败自动回滚**：执行过程中遇到文件占用、权限不足等错误时，自动恢复原文件名。
- **多级撤销**：保留最近 20 次重命名记录，重启程序后仍可撤销上一次操作；撤销前会再次检查文件状态。
- **无运行时依赖**：只用 Python 标准库；绿色文件夹版，解压即用，无需安装 Python。
- **隐私友好**：不联网、不收集遥测、不读取文件内容；撤销历史只在本机保存文件路径与时间。

## 下载与使用

### 方式一：直接使用（推荐）

1. 打开本仓库的 [Releases](../../releases/latest) 页面。
2. 下载 `BatchRenamer-v1.0.1-windows-x64.zip`。
3. 将 zip **完整解压**，进入解压后的文件夹，双击 `BatchRenamer.exe`（Windows 10/11 64 位，无需安装 Python）。

> **请保留整个文件夹**（包括同目录的 `_internal` 文件夹），不要只把 `BatchRenamer.exe` 单独复制出来。
>
> 可通过 `SHA256SUMS.txt` 校验 `BatchRenamer-v1.0.1-windows-x64.zip` 和源码包的完整性。
>
> 当前版本未购买代码签名证书，首次运行时 Windows 可能显示 SmartScreen 提示。请点击“更多信息 → 仍要运行”。如果你不放心，可按下方“从源码运行”自己运行或重新构建。

### 方式二：从源码运行

需要 Windows 10/11 64 位、Python 3.10 及以上（推荐 3.13，python.org 安装包自带 Tkinter）。

```powershell
git clone <你的仓库地址>
cd batch-renamer
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

如果只运行程序、不打包也不运行测试，可以不安装任何第三方依赖，直接使用带 Tkinter 的 Python 运行 `main.py`。

### 方式三：在 PyCharm 中打开

1. 在 PyCharm 中选择 **File | Open**，打开 `batch-renamer` 文件夹。
2. 打开项目后，若 PyCharm 没有自动识别解释器，请在 **Settings | Project | Python Interpreter** 中添加已有解释器 `.venv\Scripts\python.exe`。
3. 打开 `main.py`，点击右上角的绿色运行按钮（或按 `Shift+F10`）。
4. 运行测试：在 `tests` 目录上右键选择 **Run 'pytest in tests'**，或执行 `.\.venv\Scripts\python.exe -m pytest -q`。

`.idea/` 和 `.venv/` 都是本机环境目录，已在 `.gitignore` 中排除。PyCharm 会自动把 pytest 设为测试运行器，并识别项目使用的虚拟环境。

## 三步完成一次重命名

1. **添加文件**：点击“＋ 添加文件”选择一个或多个文件，或点击“＋ 添加文件夹”。文件夹默认只添加第一层文件；勾选“包含子文件夹”后再添加才会递归扫描。
2. **设置规则**：填写查找/替换内容、命名模板和序号参数，表格会实时显示每个文件的新名称与状态。
3. **核对并执行**：确认所有行都是“待重命名”或“保持不变”后，点击“开始重命名”，在确认框中点击“是”。完成后可在本窗口点击“撤销上次重命名”恢复。

> 提示：点击预览表格中的任意一行，底部说明栏会显示完整路径、目标路径或冲突原因。

## 命名规则详解

### 处理顺序

```text
原文件名
  → 分离主体与最后一个扩展名
  → 对主体执行“查找 / 替换”
  → 套用“命名模板”（可插入序号、日期、文件夹名等）
  → 校验 Windows 文件名与冲突
```

“查找 / 替换”**只作用于原文件名主体，不会修改扩展名**。如果想让原名保持不变，把“查找”留空即可。

### 占位符

| 占位符 | 含义 | 示例（`IMG_20261225_海边日落.jpg`） |
| --- | --- | --- |
| `{name}` | 原文件名主体（去掉最后一个扩展名，若做了查找/替换则取替换后的结果） | `IMG_20261225_海边日落` |
| `{ext}` | 最后一个扩展名，包含点；没有扩展名时为空 | `.jpg` |
| `{n}` | 序号，按“位数”补零；也可用 `{n:04d}` 这类格式单独指定宽度 | `001`（位数 3）或 `0001` |
| `{date}` | 预览/执行当天的本地日期 | `2026-12-29` |
| `{parent}` | 文件所在文件夹的名称 | `旅行照片` |

需要输出字面量大括号时写成 `{{` 和 `}}`，例如 `{{batch}}_{name}{ext}` 会得到 `{batch}_文件名.ext`。

> **扩展名说明**：模板中要保留原扩展名，请写 `{ext}`；如果模板不包含 `{ext}`，新名称就不会带原扩展名（这是有意允许的行为，可用于修改扩展名）。`{ext}` 只保留最后一个扩展名，例如 `archive.tar.gz` 的 `{name}` 是 `archive.tar`、`{ext}` 是 `.gz`；默认模板 `{name}{ext}` 仍会完整保留原文件名。

### 序号规则

- 序号按**列表顺序**分配：第一个文件使用“起始序号”，之后每个文件增加“步长”；起始序号可以为负数，步长可以为负但不能为 0。
- “位数”为 `{n}` 指定补零宽度（1–12），例如位数 4 时 `{n}` 输出 `0001`。
- `{n:05d}` 会在该占位符上覆盖“位数”设置。
- 添加文件时按自然顺序排序（`file2.txt` 在 `file10.txt` 之前）；文件夹按文件名自然顺序扫描。添加后再点击“移除选中”，序号会自动重新分配。
- 保持不变或校验失败的行也会占用序号，因此“第几个文件”与列表位置一一对应，不会因跳过某些行而错位。

### 示例

**示例 1：给照片统一加旅行前缀和三位序号**

- 原文件：`IMG_20261225_海边日落.jpg`
- 勾选“正则”，查找：`^IMG_\d{8}_`，替换：留空
- 模板：`旅行_{n:03d}_{name}{ext}`
- 结果：`旅行_001_海边日落.jpg`

**示例 2：替换文件名中的文字（默认扩展名不变）**

- 原文件：`报告_旧.docx`
- 查找：`旧`，替换：`新`，模板：`{name}{ext}`
- 结果：`报告_新.docx`

**示例 3：用正则捕获组重排日期**

- 原文件：`2026-12-29_trip.jpg`
- 勾选“正则”，查找：`^(\d{4})-(\d{2})-(\d{2})_(.+)$`，替换：`\2\3\1_\4`
- 模板：`{name}{ext}`
- 结果：`12292026_trip.jpg`

**示例 4：保留原名，只加序号**

- 原文件：`photo.jpg`
- 模板：`{name}_{n}{ext}`，起始序号 1，步长 1，位数 3
- 结果：`photo_001.jpg`

### 正则与大小写

- 正则使用 Python 的 `re` 语法；替换文本中可用 `\1`、`\g<name>` 等反向引用。
- 不勾选“正则”时按普通文本替换，替换文本里的 `\1` 不会被当作反向引用。
- “区分大小写”默认勾选；取消后，普通查找替换和正则匹配都忽略大小写。
- 正则无效、模板包含未知占位符、生成的文件名非法时，预览会把对应行标红并禁用“开始重命名”，不会修改任何文件。

## 安全机制

### 重命名前：先看预览

![冲突检测界面](docs/screenshots/conflict.png)

以下情况都会被拦截，并在表格中显示原因：

- 生成的文件名为空，或包含 `< > : " / \ | ? *`、控制字符；
- 文件名以空格或句点结尾；
- 使用了 `CON`、`PRN`、`AUX`、`NUL`、`COM1`–`COM9`、`LPT1`–`LPT9` 等 Windows 保留设备名；
- 文件名超过 255 个 UTF-16 字符；
- 多个文件会被改成同一个名称（Windows 下不区分大小写）；
- 目标名称已被列表外的文件或文件夹占用，且占用者不会在本批次中移走；
- 待重命名的源文件已不存在，或列表中包含重复文件。

只要有任意一行冲突或错误，“开始重命名”就保持禁用；不会“跳过有问题的文件只改其他文件”。这避免用户误以为全部改完了。

### 重命名中：两阶段事务

对于需要改名的文件：

1. **第一阶段**：全部改成同目录下唯一、带随机标识的临时名称；此时原有名称全部腾空。
2. **安全检查**：确认所有最终目标位置都没有被外部程序占用，绝不覆盖已有文件。
3. **第二阶段**：把临时名称改成最终名称。

因此支持这些普通批量重命名很难处理的情况：

- 文件互换：`a.txt ↔ b.txt`；
- 链式改名：`a.txt → b.txt`、`b.txt → c.txt`；
- 循环改名：`a.txt → b.txt → c.txt → a.txt`；
- 仅修改大小写：`photo.txt → Photo.txt`。

### 重命名后：失败回滚与撤销

- 任意阶段的任一操作失败，会先尝试撤销已完成的移动，再把临时名称恢复为原名称。若文件被其他程序占用，关闭占用程序后重试即可。
- 成功执行后，该批次写入本机撤销历史。点击“撤销上次重命名”会恢复这一批文件的原名称。
- 撤销前会重新检查：原文件是否还在、原名称是否已腾空、是否出现新冲突。任一条件不满足都会拒绝执行，**不会修改任何文件**。
- 最多保留最近 20 个批次；但界面一次只撤销最近一次，连续点击可逐批恢复。撤销记录通常保存在 `%LOCALAPPDATA%\BatchRenamer\history.json`，重启程序后仍然可用。如果该位置不可写，程序会自动依次回退到程序目录 `.batch-renamer-data`、`文档\BatchRenamer`、`%APPDATA%\BatchRenamer` 或用户目录 `.batch-renamer` 中第一个可写位置。
- 若文件已被手动改名/移动，撤销会提示问题。你可以选择“否”保留记录稍后再试，或选择“是”丢弃这条失效记录（只改历史记录，不动磁盘文件）。

> **重要提醒**：自动回滚用于处理运行期间的错误，不是备份系统，也不能保证断电、蓝屏、强制结束进程或外部程序同时操作文件时的原子性。处理重要文件前请先备份。

### 添加文件夹时的目录保护

- 不勾选“包含子文件夹”：只添加所选文件夹的第一层文件，不进入子目录。
- 勾选后递归添加，但会跳过名称以 `.` 开头的隐藏目录，以及 `node_modules`、`venv`、`env`、`__pycache__`（不区分大小写）。这样误选项目根目录时，不会把 `.git`、`.venv` 或依赖目录里的文件卷进来。
- 根目录下的隐藏文件（例如 `.gitignore`）仍会被添加；文件夹中的普通文件不会被额外隐藏。
- 如果明确选择 `.git` 这类目录作为根目录，它第一层的文件仍会出现在列表里，因此请先确认选中的文件夹。添加文件夹后强烈建议先检查预览列表。

## 快捷键与界面提示

| 快捷键 | 作用 |
| --- | --- |
| `Ctrl+O` | 添加文件 |
| `F5` | 立即刷新预览 |
| `Delete` | 在预览列表中移除选中的文件（仅移出列表，不会删除磁盘文件） |

可以按住 `Ctrl` 或 `Shift` 在预览列表中多选，然后点击“移除选中”。点击“清空列表”也只清空待处理列表，不删除任何磁盘文件。

## 常见问题

**提示找不到 `_internal`、缺少 DLL，或复制 exe 后无法运行？**  
文件夹版 exe 需要同目录的 `_internal` 文件夹。请保留完整解压后的文件夹结构，不要只复制 `BatchRenamer.exe` 一个文件。

**为什么模板里没写 `{ext}`，扩展名不见了？**  
因为模板就是完整的新文件名，不包含 `{ext}` 时自然不会保留原扩展名。想保留请写 `{ext}`。

**为什么 `.tar.gz` 只保留了 `.gz`？**  
`{ext}` 按最后一个点分割。默认模板 `{name}{ext}` 会完整保留 `archive.tar.gz`；如果需要给这类文件插入序号，可以写 `{name}_{n}.tar.gz` 或使用查找/替换只改主体部分。

**提示“目标名称已存在”怎么办？**  
说明列表之外已经有一个同名文件/文件夹。可以修改命名规则、把已存在的文件也加入列表参与互换/链式改名，或手动处理后重试。程序不会覆盖它。

**重命名失败但提示已恢复原文件名，是什么原因？**  
通常是文件正被其他程序占用（如 Excel、看图软件、同步盘或杀毒软件）或缺少权限。关闭相关程序后重试。若提示“部分文件未能自动恢复”，请按照弹窗中的路径手动检查，临时文件不会丢失。

**撤销按钮为什么是灰的？**  
当前没有可撤销的记录，或历史文件被清理了。历史通常保存在 `%LOCALAPPDATA%\BatchRenamer\history.json`；若该位置不可写，会回退到程序目录的 `.batch-renamer-data\history.json`、`文档\BatchRenamer\history.json`、`%APPDATA%\BatchRenamer\history.json` 或用户目录的 `.batch-renamer\history.json`。换电脑、重装系统或删除对应历史文件后，将无法撤销之前的操作。

**我可以改名文件夹吗？**  
当前版本只处理文件，不处理文件夹本身，也不支持跨文件夹移动。

**程序会联网吗？**  
不会。程序不发起网络请求、不检查更新、不收集遥测，也不会读取文件内容。你可以审计 `batch_renamer/` 下的全部源码。

## 项目结构

```text
batch-renamer/
├─ batch_renamer/
│  ├─ core.py          # 规则、模板、冲突检查、事务执行、文件夹扫描
│  ├─ history.py       # 撤销历史持久化与撤销计划
│  ├─ app.py           # Tkinter 界面
│  └─ __main__.py      # 支持 python -m batch_renamer
├─ tests/              # pytest 测试：核心逻辑 + 回滚 + 历史 + GUI 流程
├─ assets/             # 图标（png/ico）
├─ scripts/
│  ├─ build.ps1        # 测试 → PyInstaller → 整理发布包
│  ├─ package_release.py
│  └─ make_icon.py
├─ packaging/          # Windows exe 版本信息
├─ docs/               # 使用说明、截图与 Release 文案
├─ BatchRenamer.spec   # PyInstaller 文件夹版（onedir）配置
├─ main.py             # 启动入口 / 打包入口
├─ build.bat           # Windows 一键构建包装脚本
├─ pyproject.toml      # 项目元数据、pytest 与 Ruff 配置
└─ requirements-dev.txt
```

## 开发与打包

### 环境准备

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

开发依赖：PyInstaller 6.22.3、pytest 9.2.0、Pillow 13.0.0、Ruff 0.17.8。应用本身运行时不依赖第三方包（仅用标准库）。

### 运行、测试与检查

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

当前版本在本机通过 **151 项测试，1 项跳过**（跳过项需要创建目录符号链接的 Windows 权限）。GUI 测试会在本机创建并立即销毁真实 Tk 窗口，驱动应用自身的按钮、变量和回调；不是模拟鼠标键盘的端到端桌面自动化。

> 项目在 `pyproject.toml` 中为 pytest 设置了 `-s`（关闭输出捕获）。在 Windows + Python 3.13 上，同时启用 pytest 捕获与 Tkinter 时，Tcl 初始化曾出现偶发读不到库文件的问题；关闭捕获后测试稳定通过。

### 构建 Windows 发布包

在项目根目录执行以下任一方式：

```powershell
.\build.bat
```

或者：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

构建脚本会依次：运行全部 pytest → 用 PyInstaller 生成文件夹版 `dist\BatchRenamer\` → 整理 `release\`：

| 产物 | 说明 |
| --- | --- |
| `release\BatchRenamer-v1.0.1-windows-x64\` | 解压即用的便携文件夹，双击其中的 `BatchRenamer.exe` 运行 |
| `release\BatchRenamer-v1.0.1-windows-x64.zip` | 绿色版压缩包：完整便携文件夹（exe + `_internal` + 使用说明 + LICENSE） |
| `release\batch-renamer-v1.0.1-source.zip` | 源码压缩包（不含 Git、虚拟环境、缓存和构建产物） |
| `release\SHA256SUMS.txt` | 上述文件的 SHA-256 校验值 |
| `release\GITHUB_RELEASE.md` | 可粘贴到 GitHub Release 的发布文案 |

`build\`、`dist\`、`release\`、`.build-tmp\` 等已在 `.gitignore` 中排除：**发布产物不提交到 Git**，而是作为 GitHub Release 附件上传。

### 重新生成图标

```powershell
.\.venv\Scripts\python.exe scripts\make_icon.py
```

会更新 `assets/app.ico`、`assets/app.png`、`assets/logo.png`（需要 Pillow）。

## 已知限制

- 仅支持 Windows 10/11 64 位发布包；源码以 Tkinter 编写，但只在 Windows 上验证和测试。
- 仅处理同一文件夹内的普通文件；不重命名文件夹、不跨目录移动、不支持拖放、不支持逐文件覆盖规则、不支持重做（Redo）。
- `添加文件夹` 使用当时“包含子文件夹”勾选状态决定是否递归；之后切换勾选不会重扫已加入的文件，需要清空后重新添加。
- 撤销历史只对本机当前用户有效；在其他电脑或修改/删除历史文件后无法撤销旧操作。
- 执行期间若有外部程序同时改动同名文件，最终以操作系统与二次检查为准；可能出现失败并回滚，但无法完全消除竞态。
- 未签名 exe 可能触发 SmartScreen 或部分杀毒软件启发式提示；源码公开，可自行审查或重新构建。
- 发布包采用文件夹版（onedir），不能只单独分发 `BatchRenamer.exe`；移动或发布时请保留整个文件夹，或直接分发绿色版 zip。
- 不是备份或同步工具，重要文件请先备份。

## 贡献与反馈

欢迎提交 Issue 和 Pull Request。参与开发前请先运行测试与 Ruff 检查；新的重命名边界情况请优先在 `tests/` 中添加回归测试。涉及文件操作的改动必须保证“预览不落盘、冲突不执行、失败可回滚”。

## 许可证

本项目采用 [MIT License](LICENSE)。你可以自由使用、修改、再发布和商用，但需保留版权与许可声明。
