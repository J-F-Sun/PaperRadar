# PaperRadar 0.1.0

个人会议和专刊追踪工具。CLI 和 Textual 工作台共用本地 YAML 与个人记录。日常查询可离线使用，只有在 TUI 按 `o` 时才调用浏览器。不接入日历，也没有后台任务。

## 开始使用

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

## 个人计划

下面的示例会修改本地个人状态。状态可用 watching、writing、submitted、skipped。每条投稿通道独立保存。

```sh
uv run radar set isit-2027 --star --status writing --goal 2027-01-05 --note "准备初稿"
uv run radar set isit-2027 --no-star --goal - --note ""
```

TUI 中用 ↑ ↓ 或 j k 移动，/ 搜索，Enter 返回列表，Esc 清除搜索。f 循环类型，s 切换收藏，b 只看收藏，h 在进行中和含历史之间切换（含历史会额外显示已过期、已投稿和已跳过的项目，保留当前筛选），e 编辑状态、目标和备注，o 打开官网，q 退出。窄终端自动切换为上下布局。详情可滚动。

默认状态文件为 `~/.local/share/paperradar/state.json`，首次修改时创建。可用 `PAPERRADAR_STATE` 指定文件。请避免多个进程同时编辑。原清单中的 ISIT 重点标记与 JMLR 准备目标保留为文字，不预设个人状态。

## 维护数据

[原始清单](list2027.md) 保留不变。编辑 [会议](src/paperradar/data/conferences.yml)、[专刊](src/paperradar/data/special_issues.yml) 或 [关注项](src/paperradar/data/watch.yml)，保存后运行 `uv run radar check` 并重启 TUI。也可通过 `PAPERRADAR_DATA` 指向另一份包含 .yml 文件的目录。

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

## 开发验证

```sh
uv run pytest -q
uv run ruff check src tests
uv build --wheel
```
