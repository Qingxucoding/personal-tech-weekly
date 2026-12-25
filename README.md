# Personal Tech Weekly

**0.1.0-beta.8.1 · 中文公开测试候选版**

[发布说明与已知限制](RELEASE.md) · [隐私与数据流](PRIVACY.md) · [第三方许可](skills/personal-tech-weekly/THIRD_PARTY_NOTICES.md)

首次使用建议先运行下方离线演示，确认两份 Skill 能被同一宿主识别。需要实际内容时，选择对应方式。

| 希望得到的结果 | 可以这样请求 | 准备条件 |
|---|---|---|
| 本周探索版 | `$personal-tech-weekly 预览本周高星周报，附官方配图，不归档。` | Python 和公开 GitHub 网络访问。无需读取会话 |
| 针对一项任务的实践版 | `$personal-tech-weekly 我需要清洗电子表格。允许用通用技术词联网找项目，请附图文与最小实践，不读取历史。` | 可由宿主调用按需检索模块并审核公开资料 |
| 在本机匹配固定材料 | `$codex-progress-review 演示离线匹配，只用合成数据。` | Node.js 和 Python。演示不会列出本机对话 |

周报采用 Markdown，配图使用可核查的外链。安装包不包含 HTML 自动导出、每周定时器或完整桌面会话适配器。支持的任务类别见 [QUERIES](skills/personal-tech-weekly/scripts/demand.py)。真实历史自动识别仍在验证，可能无法给出推荐。

新增[按需求检索](skills/personal-tech-weekly/references/editions.md#demand)。启用前须明确同意使用通用技术词联网。先识别任务，再按公开类别搜索、人工审核并生成 6–8 项图文实践版。证据不足时少推。仍需受信宿主和编辑，未提供无人值守会话推荐。

旧版试验固定分类公开样本，默认关闭。须另行同意才能启用。可选局部过滤也须单独同意。见[双版操作](skills/personal-tech-weekly/references/editions.md)。

桌面试读可选择查看读取诊断。仅在列表提示支持时，回复如 `1/3，含诊断` 可查看所选编号的材料覆盖和识别情况。只发编号保持普通推荐流程。使用方法见[桌面交互](skills/codex-progress-review/references/desktop.md)。

从本周 GitHub 热门项目中选出值得了解的工具，再按需选择本地自述或授权会话匹配。先运行离线演示即可查看成稿。真实周报需要编辑核实仓库和用法，脚本负责采集、去重、校验和排版。

| 入口 | 能做什么 | 边界 |
|---|---|---|
| [个人技术周报](skills/personal-tech-weekly/SKILL.md) | 探索版正文、遗珠、原期项目展开、最小实践和安装评估 | 默认预览。核准后才可在本地归档探索版。不会安装项目 |
| [实践增补匹配](skills/codex-progress-review/SKILL.md) | 一次手动输入，或在受信桌面环境按编号选择会话 | 实验功能。CLI 只报告统计。生成实践预览另需受信宿主、文档证据和编辑核查 |

桌面入口仅在具备[临时隔离环境](skills/codex-progress-review/references/desktop.md)的宿主中可用。安装文件本身不会连接会话。默认不读取其他对话，不提供长期兴趣学习、定时任务或自动发布。两个入口都需显式调用。匹配效果还在跨周评估，可能没有符合条件的结果。

### 阅读图文周报

两版均支持在首段后展示一张经编辑核对的官方截图、图表或 GIF，附中文说明、原图及许可链接。无合适图片时保留文字。图片不影响项目排名。Markdown 只保存固定提交的外链，阅读器可能联网加载或缓存图片。无法加载或播放时，可点“原图”。离线演示使用虚构项目，不含外链图片。

选图和回退规则见[双版编辑说明](skills/personal-tech-weekly/references/editions.md)。本项目的 MIT 许可不涵盖外链素材。

### 工作流程与周报示例

下面的流程图概括了探索版和实践版的生成路径。实践版会先得到需求或明确授权，再把受限的通用技术类别转换为公开查询词。会话原文只在本地处理，不会作为 GitHub 搜索请求发送出去。

<p align="center">
  <img src="docs/images/workflow.svg" alt="Personal Tech Weekly 双版周报流程图" width="920">
</p>

以下两张图来自本项目 2026-12-21 的脱敏试读成稿，用于展示排版和信息密度。它们不是运行时生成的固定模板，也不包含私人会话正文。

<p align="center">
  <img src="docs/images/exploration-preview.png" alt="探索版周报示例，展示项目目录、重点推荐和项目图文卡片" width="48%">
  <img src="docs/images/practice-preview.png" alt="实践版周报示例，展示按需求筛选、项目说明和最小实践" width="48%">
</p>

截图中的项目图片仍由周报按原仓库固定提交外链加载。README 只提供示例截图，不主张这些上游素材归本项目所有。具体图片来源、原图地址和许可证链接以周报正文为准，项目自身代码许可仍见 [MIT](LICENSE)。

## 一分钟离线体验

使用可信的 Python 3.12+，自述匹配另需 Node.js（已测 24）。只用标准库和内置模块，无需 pip、npm、GitHub 令牌、额外 API 或模型。下面命令从解压目录运行。Windows 可将 python 换为 py -3，macOS 或 Linux 常用 python3。

```sh
python -B skills/personal-tech-weekly/scripts/editions.py demo
python -B skills/personal-tech-weekly/scripts/manual.py --demo
```

第一条显示两版共 8 个虚构项目。第二条用合成需求匹配到 2 个待审项目。用 `--offline` 替换 `--demo`，可在自己的交互式终端隐藏输入一段自述，仍使用虚构项目。输入上限为 4096 个 UTF-8 字节。不要把自述拼进命令、脚本、历史记录或临时文件。更多边界见[隐私说明](PRIVACY.md)。

## 安装与验证

解压前核对配套的 .zip.sha256。Windows 用 `Get-FileHash -Algorithm SHA256 文件名.zip`，Linux 用 `sha256sum -c 文件名.zip.sha256`，macOS 用 `shasum -a 256 文件名.zip`。校验值只能比对文件内容，来源仍须独立确认。

保留解压目录供管理使用。先关闭正在运行的周报任务，选一个可信的、本地的、已存在的 Skills 父目录。两个入口以同级目录安装。没有默认目标，未加 `--apply` 只预检。下例使用空的演练目录，不会自动注册到宿主。

**Windows PowerShell**

```powershell
$dest = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $dest
python -B manage.py install --target "$dest"
python -B manage.py install --target "$dest" --apply
python -B manage.py verify --target "$dest"
python -B "$dest/personal-tech-weekly/scripts/editions.py" demo
python -B manage.py uninstall --target "$dest" --apply
```

**Linux / macOS**

```sh
dest="$(mktemp -d)"
python3 -B manage.py install --target "$dest"
python3 -B manage.py install --target "$dest" --apply
python3 -B manage.py verify --target "$dest"
python3 -B "$dest/personal-tech-weekly/scripts/editions.py" demo
python3 -B manage.py uninstall --target "$dest" --apply
```

正式启用时，经本人确认后将目标换成宿主实际使用的 Skills 父目录，执行安装和验证，保留两份目录并重新加载宿主。宿主若没有受信本地管道，只使用公开探索和离线演示。请勿将周报输出目录设为 Skill 安装目录。安装目录内运行 Python 脚本时请带 `-B`，避免生成会阻止升级校验的字节码缓存。

## 生成真实周报

以下第 3、4 步针对旧版固定材料匹配。需要按任务联网查找时，按[按需检索说明](skills/personal-tech-weekly/references/editions.md#demand)执行。该入口面向受信宿主，需要人工核对来源和项目用途。仅安装文件不会自动生成实践稿。

1. 在空的专用周报工作目录显式请求“$personal-tech-weekly 请预览本周 GitHub 高星项目和遗珠，不归档”。采用上海日期，按周一划期。真实采集需要联网。
2. 也可从专用目录运行 `python -B "<脚本目录>/editions.py" plan --edition base --date YYYY-MM-DD --metrics`。替换为绝对脚本目录与上海当天日期。返回的是候选 JSON。按[选稿及预览](skills/personal-tech-weekly/references/editions.md)核查后，在内存中补充 edit，依次交给 select 和 preview。首选 6–8 项，资料不足时减少。累计 Star 和周增分列，只有周榜提供周增。
3. 想尝试自述时，用 `python -B "<脚本目录>/manual.py" --public`。它会先联网获取固定的公开数据，再提示本地输入。若同周探索稿未归档，要逐条附加已公开的 `--seen owner/repo:family`，包括遗珠。缺少原清单时无法保证跨版去重。CLI 不启用文档预取。
4. 查看结果中的 status。no-material 表示输入为空，no-intent 表示未识别到需求，no-candidates 表示无合适候选，review-pending 表示等待核查。受信宿主只有在事先获准固定预取公开文档后才可尝试实践预览。审核完成仍无合格项时为 no-qualified。没有合格结果就停止。
5. 对已展示项目可以请求“展开 A01”“评估 P01 安装条件”或反馈“P02 试用时权限不足”。参考[单项实践](skills/personal-tech-weekly/references/practice.md)与[编号操作](skills/personal-tech-weekly/references/actions.md)。编辑判断、文档核实、实际测试三者应分别标明。

## 试用按编号选择

显式请求“用合成会话演示实践增补”。宿主用内置三条样例演示，回复编号不会读取历史。希望使用真实会话时需另行授权。在预审模式下先准备并审核同日公开材料，材料不足就不列举。默认公开批次最多预取三份 README，需单独同意。仅当 --seen 全部来自本期已公开的探索版清单时，可显式加 --public-seen 提前排除这些仓库。不要使用私人阅读记录决定网络请求。

桌面试验仅按已审核项目的具体能力选择预先排版的文章。覆盖范围小，可能没有推荐。没有会话工具或受信环境时仍可使用手动自述。详见[宿主接入与验收](skills/codex-progress-review/references/desktop.md)。

## 网络与代理

周榜需要访问 `github.com`，新建和活跃检索需要访问 `api.github.com`。浏览器能打开 GitHub 时，运行脚本的终端或桌面宿主仍可能无法访问 API。开发复测中曾在配置代理后恢复采集。若网络需要代理，确认启动脚本的进程能使用对应的 HTTPS 代理。能直连时不用额外设置。

按 [采集故障排查](skills/personal-tech-weekly/references/operations.md) 区分超时、DNS、TLS、代理、限流和数据失效。缺源要披露，全部失败时停止。不要关闭证书校验或分享代理地址、账号、令牌、完整环境及原始日志。

## 升级、迁移与回退

- 首次安装遇到同名旧版会停止。旧开发版的归档、长期偏好与回顾接口不迁移。先备份两个旧目录，经确认后移到宿主发现范围以外，再安装并验证。不自动覆盖或导入私人档案。
- 默认使用新的空工作目录。需要延续去重时，另行确认后在独立副本中保留原有的 周报归档/双版 和 data/github-picks/history.json。仅在希望沿用已确认排除和收藏时带入 edition-feedback.json。如有旧版未完成发布，先在旧版解决。不要迁入对话、兴趣设置或临时草稿。
- 升级前使用旧包 verify，单独备份两个完整安装目录，保留原包。在新版目录执行 `python -B manage.py upgrade --target "<目标>"`，通过后追加 `--apply`，再 verify。当前升级器仅接受清单兼容的托管版本。标记只用于识别和检查意外改动，不提供来源认证。
- 卸载用 `python -B manage.py uninstall --target "<目标>"` 预检，确认后追加 `--apply`。只移除两个完整、未修改的托管目录。回退可先用当前包卸载，再用原包安装，或在原路径恢复完整备份。工作目录不随卸载移除。
- 碰到自定义文件、缓存、链接或摘要变化会停止，先备份检查。普通切换异常会尝试回退。意外断电或文件占用可能留下 .ptw-lock 或 .ptw- 开头的暂存目录，停止并核对两个入口及备份后再恢复，切勿盲目清理。操作时不要并发修改目标。

## 测试与构建

```sh
python -B -m unittest discover -s tests
node --test tests/manual.test.cjs tests/session.test.cjs tests/topics.test.cjs
python -B build.py
```

测试使用临时目录和合成数据。缺少 Node 时 Python 会跳过自述管道测试，不能据此宣称完整通过。构建器只从显式清单生成 dist 下的 ZIP 和 SHA-256，不发布。已存在的同名不同内容文件不会覆盖。贡献时请保留离线测试、来源说明与隐私边界，提交前核查分发清单，不提交本地数据和生成物。

项目代码采用 [MIT](LICENSE)。另见[第三方来源及保留许可](skills/personal-tech-weekly/THIRD_PARTY_NOTICES.md)。
