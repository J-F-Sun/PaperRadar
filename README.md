# PaperRadar 0.4.2

**[MIT-NC 非商业许可](LICENSE)** · 商业使用须事先取得版权持有人的书面授权。

**PaperRadar 默认追踪分子通信（Molecular Communication）方向的会议、Workshop 和期刊专刊（Special Issues，SI）**，包括 MolCom、ACM NanoCom 和 IEEE T-MBMC 相关专刊。你也可以在 TUI 中通过官网或 CFP 链接添加其他研究方向的订阅。

CLI 和 Textual 工作台共用本地 YAML 与个人记录。TUI 默认打开时检查到期订阅，退出即停止。CLI 本地查询可离线使用。无需常驻进程，不接入 LLM 或日历。

**设计参考**　PaperRadar 借鉴了 [CCF Deadlines（ccfddl/ccf-deadlines）](https://github.com/ccfddl/ccf-deadlines) 用 YAML 组织会议届次、投稿截止时间和时区的做法，并针对本地使用增加了专刊追踪、长期订阅与变更审核。

## 开始使用

### 独立程序（无需 Python 或 uv）

在 GitHub 仓库的 **Releases** 中选择对应的压缩包，解压后在该目录的终端运行。首次发布前，可从 **Actions → PaperRadar binaries** 成功运行的 Artifacts 中下载，先解开 GitHub 提供的外层 ZIP。

| 平台 | 压缩包 | 解压后启动 |
|---|---|---|
| Windows x64 | `paperradar-windows-x64.zip` | `.\paperradar-windows-x64.exe` |
| macOS Apple Silicon | `paperradar-macos-arm64.tar.gz` | `./paperradar-macos-arm64` |
| macOS Intel | `paperradar-macos-x64.tar.gz` | `./paperradar-macos-x64` |
| Linux x64（glibc，基于 Ubuntu 22.04 构建） | `paperradar-linux-x64.tar.gz` | `./paperradar-linux-x64` |

Windows 可双击解压后的 EXE，macOS 和 Linux 可用 `tar -xzf 压缩包文件名` 解压。程序未做开发者身份签名或 Apple 公证，系统可能提示未知发布者。请确认下载来源，并用 Release 中的 `SHA256SUMS` 核对压缩包。

独立程序不带参数直接打开 TUI，按 `q` 退出。只想手动联网时加 `tui --manual`。下面的 CLI 示例可把 `uv run radar` 换成表中的启动命令，例如 `.\paperradar-windows-x64.exe list --all`。程序内置默认 YAML，个人订阅、收藏和备注保存在用户主目录，升级时替换可执行文件即可。

### 从源码运行

在项目目录用 uv 运行，Python 需要 3.12 或更高版本。

```sh
uv sync --locked
uv run radar
uv run radar tui
```

| 查询 | 命令 |
|---|---|
| 最近一项 | `uv run radar next` |
| 未来 60 天的专刊 | `uv run radar list --type si --days 60` |
| 研究标签 | `uv run radar list --tag pinn` |
| 搜索 | `uv run radar search diffusion` |
| 投稿要求、原时区和出处 | `uv run radar show isit-2027` |
| 收藏列表 | `uv run radar list --starred` |
| 所有记录含历史 | `uv run radar list --all --json` |
| 校验本地数据 | `uv run radar check` |

`--type` 支持 conference、workshop、si、journal 和 watchlist。默认隐藏日期已过、submitted 和 skipped 项。无精确时刻的日期按本机日历日计算，到次日即归入历史，临近截止请复查官网。AoE 按 UTC−12 换算，本地日期可能比官网晚一天。个人目标独立于官方截止，不改变排序或倒计时。

## 平台兼容性

以下为 v0.4.2 的本地验证记录。其他平台的独立程序验证结果以对应的 Actions 运行记录为准。

| 平台 | 验证范围 |
|---|---|
| macOS Apple Silicon | 60 项测试通过，独立可执行文件已验证 CLI、内置数据和 TUI 弹窗 |
| Windows x64 | 二进制依赖安装预演通过，包含时区数据库，未在 Windows 实机运行 |
| Linux x86_64、ARM64（glibc） | 二进制依赖安装预演通过，未在 Linux 实机运行 |
| macOS Intel | 二进制依赖安装预演通过，未在 Intel Mac 实机运行 |

[跨平台 CI](.github/workflows/test.yml) 配置了 Windows、macOS 和 Ubuntu 测试。实际终端的字体、快捷键和配色可能有差异。如果某个组合键被终端拦截，可用 Tab 切换焦点并按 Enter 操作。

## 投稿列表与订阅源

在 TUI 主界面按 `f` 或 `F`，依次切换全部、Conference、Workshop、Special Issue 和 Journal。搜索、收藏和历史视图也只展示投稿项目。

按 `u` 查看按类型排列的年度会议、年度 Workshop、常规期刊和专刊订阅源。单独订阅的专刊也可在这里管理。选中专刊订阅源可查看主题关键词。按 `a` 添加专刊列表后，订阅源保留在管理面板，发现的新专刊经 `i` 审核接受后才出现在主列表。已有 Watchlist 记录和 CLI 的 `--type watchlist` 查询仍然可用。

## v0.4.2 弹窗快捷键与 DDL 高亮

右侧详情用**红色粗体**标出当前截稿日。若已确认时刻和时区，原时区与本地截止时间都会高亮。延期前的日期、个人目标和左侧列表的紧急程度配色保持原样。无固定截稿日的期刊不会显示红色日期。

各弹窗的按钮会显示快捷键。在主列表按 `?` 可以查看完整键位表。

| 界面 | 键盘操作 |
|---|---|
| 订阅管理（`u`） | `r` 检查此项，`R`（Shift+R）检查全部，`p` 暂停或恢复 |
| 待审核（`i`） | `y` 接受，`n` 忽略，均作用于当前选中项 |
| 订阅与审核 | ↑ ↓ 或 `k` `j` 选择，`Ctrl+↑` / `Ctrl+↓` 滚动详情，`o` 打开官网，`Esc` 返回 |
| 添加（`a`） | `Ctrl+R` 读取网址，在网址栏也可按 Enter |
| 添加与编辑（`e`） | `Ctrl+S` 保存，`Esc` 取消 |

也可用 Tab 和 Shift+Tab 切换控件，Enter 触发已聚焦的按钮。主列表的 `r` 仍刷新全部启用的订阅。

## v0.4.1 检查结果和备用来源

按 `u` 或使用 `uv run radar subscriptions` 查看每项的最近检查、上次成功、来源和失败原因。旧版未记录成功时间，升级后显示「暂无记录」，直到首次成功核验。失败或等待发布不会覆盖已有的成功时间。

| 状态 | 计入异常 | 含义 |
|---|---|---|
| 正常 / 正常（备用来源） | 否 | 检查完成，日期类项目已找到对应投稿通道的日期 |
| 尚未到检查时间 | 否 | 本届仍开放或尚未到下一届的发现阶段 |
| 等待发布 | 否 | 暂无确定日期，或预测的下一届网址还无法确认 |
| 访问受限 | 是 | 已有来源返回 401、403 或要求验证 |
| 网络异常 | 是 | 网络连接、下载或域名解析出错 |
| 解析异常 | 是 | 已有项目缺少可核验日期、页面失效或备用日期与原记录冲突 |

**下届发现**按本届最晚截止日判断，手动刷新也不会提前访问预测网址。截稿后每 30 天检查一次，会议结束后改为每 14 天。缺少官方 CFP 发布日时，以当届最早截稿日后 275 天作为下一轮征稿季的估计起点，此后每 7 天检查。没有完整日期时等到会期结束，若会期也未知则等届次年份结束。预测网址返回 401、403、404、410 或域名未注册，只能说明下一届尚未确认。连接超时仍会提示网络异常。

**备用来源**可在 `a` 添加会议、Workshop 或单个专刊时填写多个官方链接，空格分隔。内置记录可在当届 YAML 上设置 `fallback_urls` 列表和 `event_end`。先检查主网址，再使用不同的项目网址和备用链接，提取成功即停止。备用日期早于现有日期时提示复核，不用它回退数据。其他变化仍须按 `i` 审核，候选中标明备用来源。固定链接仅供这一届使用。

## v0.4.0 Assisted 模式

打开 `uv run radar tui` 即可浏览本地数据。程序同时检查已到刷新时间的订阅，每隔 5 分钟重新判断，不会每 5 分钟请求所有网站。第一次打开 v0.4.0 时，旧版没有精确检查时间的订阅会重新检查。按 `q` 可直接退出，已完成的订阅会单独保存结果。未完成的检查下次打开时重试，关闭期间不检查也不发送通知。

| 操作 | 效果 |
|---|---|
| `r` | 立即刷新所有启用的订阅，包含历史记录，检查中不会重复发起 |
| `u` | 查看每项上次检查结果和失败原因，检查单项或暂停订阅 |
| `i` | 对照来源审核变动。接受后才改变正式日期或新增项目，忽略后同一候选不再重复提示 |
| `uv run radar tui --manual` | 关闭本次会话的自动检查与临期提醒，仍可手动刷新 |
| `uv run radar update` | 在命令行执行一次完整检查，结果同样进入待审核列表 |

状态栏显示模式、进度或最近一次尝试的本地时间、待审核数量及有异常的启用订阅数。预测的下一届站点尚未发布时不计入异常。网页能打开也不保证找到了日期，重要投稿请复核官网。提醒只在终端内显示，包括 7 天内的截止日及新发现的变更。检查不会修改已确认的日期、个人目标或收藏。

| 距离截稿日 | 自动检查间隔 |
|---|---|
| 超过 90 天 | 7 天 |
| 31–90 天 | 3 天 |
| 8–30 天 | 1 天 |
| 当天至 7 天 | 6 小时 |
| 已过 1–7 天 | 1 天，留意临时延期 |
| 已过 7 天以上 | 停止该届的自动日期检查 |

同一届多个通道按最短有效间隔检查。待定日期和专刊列表每天检查一次。期刊指南每 7 天检查一次，下一届按上方的发现策略检查。网络失败后自动检查至少间隔 1 小时。暂停的订阅不参加刷新。

Windows 建议使用 Windows Terminal 与 PowerShell。以上 uv 命令也可在 macOS、Linux 运行。数据文件使用 UTF-8，Windows 安装时会带上时区数据。默认个人文件在用户主目录下的 `.local/share/paperradar/`。v0.4.0 移除了旧的 `radar schedule` 命令，不创建系统任务。若以前自行安装过旧定时任务，升级不会自动卸载。

## v0.3.0 自定义显示名称

在 TUI 选中项目，按 `e` 编辑缩写或短标题，按 `Ctrl+S` 保存。清空后保存可恢复官方原名，按 Esc 取消。已过期项目可按 `h` 找到。

- 年度会议和 Workshop 只需填写缩写，例如 `IEEE WCNC`。同一订阅的历届和后续届次、各投稿通道共用缩写，列表自动显示 `IEEE WCNC 2027` 等名称。
- 期刊可设置简称。专刊短标题只用于该专刊，例如 `T-MBMC · MolComplex`，不会改变同刊其他专刊。
- TUI 和 CLI 列表使用自定义名称，详情保留原名。搜索两者均可，JSON 的 `display_title` 为显示名称，`venue.title` 为原名。
- 简称存储于个人状态文件的 `_aliases` 中。官方数据和订阅 ID 保持不变。

## v0.2.0 长期订阅

按 `a` 粘贴公开 CFP、会议官网、期刊指南、专刊列表或含文字的 PDF 链接，按 Enter 读取。核对预填名称、类型、会议年份和投稿通道，按 Ctrl+S 或点击确认保存。连接或下载超时会重试一次。ComSoc 活动页读取失败时按网址预填名称和年份，日期留空。已过期的项目保存后自动显示历史。抓取失败可以直接手填，Esc 取消。日期可以填 `2028-01-10` 或 `Regular=2028-01-10; WiP=2028-02-01`。留空表示待定。日期只精确到天，新录入的记录不推测时区。

按 `u` 查看订阅、暂停或恢复、检查单项或全部。按 `i` 查看候选的来源、日期与提取依据，打开官网核对后接受或忽略。按 Esc 返回列表。暂停只停止检查，保留旧项目。首次添加时的确认直接保存项目，后续联网检查只生成待审核候选。审核日期变更后，旧时刻和时区不会自动套用到新日期。

| 订阅方式 | 检查内容 |
|---|---|
| 年度会议 / Workshop | 检查当届日期，尝试替换 URL 中的年份或读取固定主页的同站下一届链接。接受新一届后继续检查下一年，旧届个人状态独立保留 |
| 常规期刊 | 记录投稿指南正文摘要值，之后若正文变化则提示复查。动态内容也可能触发 |
| 单个专刊 | 跟踪该 CFP 的投稿日期 |
| 专刊列表 | 查找同站专刊链接，尝试读取表格末列的日期，缺失时待定。可用逗号分隔标题关键词，匹配任意一项即可 |

[内置订阅](src/paperradar/data/subscriptions.yaml) 包含八个会议系列、JMLR、T-MBMC 和 JSAC。ICC 延续原来的 Workshop Papers 入口。T-MBMC 接收所有匹配链接，JSAC 按分子通信、IoBNT、纳米通信等关键词筛选。原有 18 个 track ID 不变。个人新增及审核结果保存在状态文件旁的 `state.subscriptions.json`，不会改写内置 YAML。备份时请同时保存这两个 JSON 文件。已审核的本地项目优先于同 ID 的内置数据。

```sh
uv run radar subscriptions
uv run radar update icc
uv run radar update
uv run radar inbox
uv run radar approve <候选ID>
uv run radar approve <候选ID> --reject
```

检查只读取公开 HTTP(S) 标准端口，限制 6 MB，PDF 读取前 8 页，不运行网页脚本。使用日期规则与关键词，可能漏报、误报。官网更换域名、限制访问或未发布下一届时，不能保证发现。可从订阅面板查看错误，在官网恢复后重试。已知新地址时可以暂停旧订阅，再添加新网址。请核实原始 CFP，尤其是多轮投稿、延期及不同时区。

## 个人计划

下面的示例会修改本地个人状态。状态可用 watching、writing、submitted、skipped。每条投稿通道独立保存。

```sh
uv run radar set isit-2027 --star --status writing --goal 2027-01-05 --note "准备初稿"
uv run radar set isit-2027 --no-star --goal - --note ""
```

TUI 列表中按 `?` 查看完整快捷键，按 Esc 或 ? 返回。按 `H` 回到首页，清除搜索、类型、只看收藏和历史筛选，定位到第一条。用 ↑ ↓ 或 j k 移动，/ 搜索，Enter 返回列表，Esc 清除搜索。f 正向切换类型，F 反向切换类型，s 切换收藏，b 只看收藏，h 在进行中和含历史之间切换（含历史会额外显示已过期、已投稿和已跳过的项目，保留当前筛选），e 编辑简称、状态、目标和备注，o 打开官网，q 退出。窄终端自动切换为上下布局。详情可滚动。

默认状态文件为 `~/.local/share/paperradar/state.json`，首次修改时创建。可用 `PAPERRADAR_STATE` 指定文件。请避免多个进程同时编辑。原清单中的 ISIT 重点标记与 JMLR 准备目标保留为文字，不预设个人状态。

## 维护数据

原清单已迁移到 YAML，可用 `git show 430cfcc:list2027.md` 查看历史版本。源码用户可编辑 [会议](src/paperradar/data/conferences.yml)、[专刊](src/paperradar/data/special_issues.yml) 或 [关注项](src/paperradar/data/watch.yml)，保存后运行 `uv run radar check` 并重启 TUI。也可通过 `PAPERRADAR_DATA` 指向另一份包含 .yml 文件的目录。

每项包含标题、类型、研究标签、来源、查阅日期、备注与 tracks。每个 track 的 id 全局唯一，关联个人状态。confirmed 表示已核实日期，extended 需附 previous，conflict 需附说明且采用较早的工作日期。estimated、pending、rolling 仅用 hint 记录预计时间或关注原因，不填 deadline。仅在确认截止时刻与时区后一起填写 clock 和 zone（AoE 或 IANA 名称）。

### 2026-12-24 官方来源核验

本次核验聚焦初稿截止日。来源是查阅时的快照，check 只做本地校验，不联网检查延期。

| 原条目与官方来源 | 结果 |
|---|---|
| [T-MBMC Agentic AI](https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp/agentic-ai-autonomous-bio-cyber-interfaces-molecular-communications-and-iobnt) | 2026-12-30 |
| [ISIT](https://2027.ieee-isit.org/) | [原通知](https://www.itsoc.org/news/isit-2027-paper-submissions-are-now-open) 1 月 10 日，官网延至 2027-01-15 23:59 AoE |
| [MolCom](https://molecularcommunications.org/call-for-papers-abstracts-and-letters/) | Letter 从 2026-12-18 延至 2027-01-15，Abstract 同日 |
| [ICC Workshop](https://icc2027.ieee-icc.org/authors/call-workshop-papers) | 2027-01-17 |
| [BICT](https://bionetics.eai-conferences.org/2027/call-for-papers/) | 2027-01-28 |
| [T-MBMC Bridging](https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp/bridging-biology-and-engineering-iobnt-experimental-platforms-simulation-and-data-generation-intelligent-and-biocontrol-systems) | 2027-01-29 |
| [T-MBMC MolComplex](https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp/molecular-communications-complex-diffusive-environments-anomalous-transport-confined-geometries-and-bio-inspired-applications) | 2027-02-15 |
| [T-MBMC Medical Devices](https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp/molecular-communication-enabled-medical-devices-molecular-signals-sensing-and-actuation) | 2027-03-01 |
| [IEEE-NANO](https://2027.ieeenano.org/submission/) | 论文按汇总页和 [CFP](https://ieeenano.org/wp-content/uploads/NANO_2027_call_for_abstract_v2.pdf) 的 2027-02-20 准备，[论文说明](https://2027.ieeenano.org/paper-submission/) 曾列 03-05。摘要 04-01 |
| [T-MBMC Physical AI](https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp) | 2027-03-31 |
| [ACM NanoCom](https://nanocom.acm.org/nanocom2027/cfp.php) | Regular 2027-03-31，WiP 2027-04-10 |
| [GLOBECOM](https://www.comsoc.org/conferences-events/ieee-global-communications-conference-2027) | 悉尼，2027-12-12 至 16 日。4–5 月投稿为原清单估计 |
| [JMLR](https://jmlr.org/author-info.html) | 常规投稿，未列固定截稿日 |
| [WCSP](http://www.ic-wcsp.org/) | 官网仍为 2026 届，2027 年 8 月下旬仅为估计 |
| [JSAC](https://www.comsoc.org/publications/journals/ieee-jsac/cfp) | 关注专刊列表，尚未确认直接匹配的主题 |

## 构建和发布

[独立程序工作流](.github/workflows/bundle.yml) 在推送到 `main`、推送 `v*` 标签或手动触发时，分别在四种原生环境中构建。每个任务都在临时目录用独立程序检查版本、数据、时区和 TUI 订阅弹窗，通过后上传压缩包。

只有推送版本标签且全部构建成功时才创建 GitHub Release，附带四个压缩包和 SHA-256 校验文件。发布前确保版本号与标签一致，例如版本 `0.4.2` 对应标签 `v0.4.2`。仓库需允许发布任务使用 `contents: write`。

在本机复现当前平台的构建，输出位于 `dist/`。

```sh
uv run --locked --no-default-groups --group bundle python scripts/bundle.py
```

## 许可与商业授权

PaperRadar 采用自定义的 [MIT Non-Commercial License（MIT-NC）](LICENSE)。与标准 MIT 许可证不同，本许可仅允许非商业用途，包括非商业的个人使用、教学和学术研究。你可以在此范围内修改和分发程序。分发源码、修改版或二进制程序时，请保留版权声明和完整许可文本。

如需销售软件、集成到付费产品或用于提供收费服务，请先向版权持有人 [J-F-Sun](https://github.com/J-F-Sun) 申请书面授权。第三方依赖和材料适用各自的许可证。完整条款以 [LICENSE](LICENSE) 为准。

## 开发验证

```sh
uv run pytest -q
uv run ruff check src tests scripts
uv build --wheel
```
