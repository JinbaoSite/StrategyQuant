# StrategyQuant

[打开策略排行榜](https://jinbaosite.github.io/StrategyQuant/) · [查看发布记录](https://github.com/JinbaoSite/StrategyQuant/actions/workflows/strategyquant-pages.yml)

排行榜仅展示「动态仓位控制」和「非对称止盈」。两个策略都属于加密货币市场，交易 BTC 和 ETH 永续合约。市场筛选支持加密货币和美股，美股暂未收录策略。首页默认按最近 90 个回测日的收益率排序，支持切换区间、按回撤和夏普比率等指标排序、筛选及 CSV 导出。

![策略排行榜](StrategyQuant-preview.png)

## 策略详情

- **策略概览** 展示信号、入场、仓位控制和平仓流程，保留原始试验编号。
- **历史回测** 展示权益变化、区间指标和逐笔平仓记录。UTC 回测日期为 2025-01-01 至 2026-12-13。
- **实时模拟** 使用 Gate 公开小时行情，从 2026-12-15 00:00 UTC 起为各策略独立模拟 1,000 USDT 的账户。展示权益、持仓、止盈止损和已平仓记录，不连接交易账户。

回测区间曾用于筛选策略。历史回测和模拟结果均不代表未来收益。区间回撤按小时收盘权益计算，原报告全期回撤和模拟账户回撤包含盘中估算。胜率按区间内平仓的完整交易计算。夏普比率按 365 天年化，无风险利率设为 0。

### 模拟账户与仓位

桌面端显示仓位表，手机端显示持仓卡片。切换「当前仓位」和「历史仓位」可查看未平仓合约或已平仓明细。仓位默认采用同一小时的 Gate 标记价格，可切换为成交收盘价。缺少标记价格时自动使用收盘价并提示。账户权益和收益曲线始终按成交收盘价计算。

仓位价值和未实现盈亏参考 [Gate 仓位价值说明](https://www.gate.com/zh/help/futures/futures/22147/position-value-calculation) 与 [Gate 合约盈亏和收益率说明](https://www.gate.com/zh/help/futures/perpetual/22155/Instructions-of-PNL-Calculation)。杠杆标签显示策略上限，预估保证金使用开仓价值、杠杆上限和模拟手续费计算。预估强平价基于本模拟器的单仓全额权益规则及 0.5% 维持保证金率，仅供理解模拟结果。

## 本地预览

直接打开 [docs/index.html](docs/index.html)，或运行 `python -m http.server 8000 --directory docs`，访问 [本地页面](http://localhost:8000/)。网站使用相对路径和哈希路由，无需前端构建或外部 CDN。

## 刷新与发布

[GitHub Actions 工作流](.github/workflows/strategyquant-pages.yml) 在 main 分支更新、手动运行及每小时第 12 分钟触发，使用 Python 3.11 和 [requirements.txt](requirements.txt) 中的依赖。部署产物仅包含 `docs/`，不会把模拟更新提交到分支。在线模拟页面每分钟检查已发布快照，实际数据时间以页面标注为准。

- `docs/strategies.js` 为历史快照，`docs/simulation.js` 为模拟快照。主分支推送时若刷新失败，会发布仓库内已有快照。定时和手动刷新失败会保留现有部署。
- `build_site.py --only simulation` 使用 `seed/` 中的公开预热行情、策略参数与私有模型，按小时回放至最近已收盘时刻。工作流从仓库密钥 `SQ_MODELS` 读取模型。维护者可在本地运行 `python pack_models.py /path/to/research | gh secret set SQ_MODELS -R JinbaoSite/StrategyQuant` 来更新密钥。
- 本地重建需要自行提供私有研究文件。将各策略的 `report.json` 和 `equity.csv.gz` 放到 `research/trial-<编号>/` 后执行 `python build_site.py`，仅重建历史可用 `python build_site.py --only history`。模型权重与原始账本未包含在公开仓库中。
