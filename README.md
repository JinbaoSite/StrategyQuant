# StrategyQuant

[打开策略排行榜](https://jinbaosite.github.io/StrategyQuant/) · [查看发布记录](https://github.com/JinbaoSite/StrategyQuant/actions/workflows/strategyquant-pages.yml)

排行榜仅展示「动态仓位控制」和「非对称止盈」。两个策略都属于加密货币市场，交易 BTC 和 ETH 永续合约。市场筛选支持加密货币和美股，美股暂未收录策略。首页默认按最近 90 个回测日的收益率排序，支持切换区间、按回撤和夏普比率等指标排序、筛选及 CSV 导出。

![策略排行榜](StrategyQuant-preview.png)

## 策略详情

- **策略概览** 展示信号、入场、仓位控制和平仓流程，保留原始试验编号。
- **历史回测** 展示权益变化、区间指标和逐笔平仓记录。UTC 回测日期为 2025-01-01 至 2026-12-13。
- **实时模拟** 使用 Gate 公开行情，从 2026-12-15 00:00 UTC 起为各策略独立模拟 1,000 USDT 的账户。展示权益、持仓、止盈止损和已平仓记录，不连接交易账户。

回测区间曾用于筛选策略。历史回测和模拟结果均不代表未来收益。区间回撤按小时收盘权益计算，原报告全期回撤和模拟账户回撤包含盘中估算。胜率按区间内平仓的完整交易计算。夏普比率按 365 天年化，无风险利率设为 0。

### 模拟账户与仓位

桌面端显示仓位表，手机端显示持仓卡片。「当前仓位」和「历史仓位」分别展示持仓和平仓明细。「订单记录」按时间倒序列出每次开仓、平仓的成交方向、数量、均价、成交额与原因，含当前持仓的开仓单。仓位默认采用同一根 5 分钟线的 Gate 标记价格，可切换为成交收盘价。缺少标记价格时自动使用收盘价并提示。账户权益和收益曲线始终按成交收盘价计算。

仓位价值和未实现盈亏参考 [Gate 仓位价值说明](https://www.gate.com/zh/help/futures/futures/22147/position-value-calculation) 与 [Gate 合约盈亏和收益率说明](https://www.gate.com/zh/help/futures/perpetual/22155/Instructions-of-PNL-Calculation)。杠杆标签显示策略上限，预估保证金使用开仓价值、杠杆上限和模拟手续费计算。预估强平价基于本模拟器的单仓全额权益规则及 0.5% 维持保证金率，仅供理解模拟结果。

## 本地预览

直接打开 [docs/index.html](docs/index.html)，或运行 `python -m http.server 8000 --directory docs`，访问 [本地页面](http://localhost:8000/)。网站使用相对路径和哈希路由，无需前端构建或外部 CDN。

## 全天模拟与发布

[GitHub Actions](.github/workflows/strategyquant-pages.yml) 以 UTC 每小时的第 01、06、11 分钟起每隔 5 分钟运行一次，全天共 288 个计划时点。避开整点并留出行情落库时间。推送 main 或手动运行也能刷新。[查看执行和发布记录](https://github.com/JinbaoSite/StrategyQuant/actions/workflows/strategyquant-pages.yml)。

每轮执行 `python build_site.py --only simulation`，读取两个合约已收盘的 5 分钟线、资金费和相同时刻的标记价格。UTC 2026-12-20 10:00 以前用归档小时线复现原账本，此后按 5 分钟检查止盈、止损、强平和浮动盈亏。开仓与反向信号仍每 8 小时以此前已收盘的小时线判断，跟踪止损仅在小时结束时更新。资金费只结算在对应时段的第一根 5 分钟线。

- 每次从固定起点重放至最近完整时段，漏跑会补算，重复运行不重复记账。仅缓存完整的 5 天行情块，缓存丢失可自行重建。曲线最近 7 天保留切换后的 5 分钟数据，更早记录按小时展示。
- 缺失行情或资金费时重试，失败不会部署。标记价格单独缺失时明确标注使用成交收盘价。页面每分钟和切回前台时检查新快照，延迟超过 15 分钟会提示。部署只发布 `docs/`，不会每 5 分钟提交代码。
- [GitHub 定时器](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) 可能排队或漏跑，公开仓库连续 60 天无活动时可能被停用。工作流使用自定义 Pages 部署，实时模拟详情采用北京时间，行情区间终点为最后一根已收盘行情的截止时间，「更新于」取成功生成快照的实际时间。历史回测与 CSV 导出使用 UTC。手动补跑可使用 `gh workflow run strategyquant-pages.yml -R JinbaoSite/StrategyQuant --ref main`。
- 模型来自 GitHub Actions 密钥 `SQ_MODELS`。维护者可运行 `python pack_models.py /path/to/research | gh secret set SQ_MODELS -R JinbaoSite/StrategyQuant` 更新。工作流不会输出权重或发送真实订单。
- 本地使用 Python 3.11 安装 `requirements.txt`，运行 `python -m unittest -v` 离线验证。重建历史需提供私有 `research/trial-<编号>/report.json` 和 `equity.csv.gz`，再运行 `python build_site.py --only history`。模拟仅需要两个报告或模型密钥与已生成的历史快照。

### 补发脚本

在已通过 GitHub CLI 登录并有本仓库 Actions 写权限的 Linux 主机上，运行 `python3 live.py` 可持续检查发布进度，按 Ctrl+C 停止。脚本在每个 5 分钟时段结束 25 秒后检查线上数据和工作流记录。若这一期缺少快照，且没有对应的进行中或已成功执行的任务，就触发 main 上的发布工作流。网络中断后会在下一期再次检查。

使用外部定时器时，每 5 分钟调用一次 `python3 live.py --once` 即可。同一目录下的文件锁防止检查脚本重叠运行。脚本只需 GitHub CLI 凭据，无需 Gate 密钥或本地模型。GitHub Actions 本身的定时触发独立运行。
