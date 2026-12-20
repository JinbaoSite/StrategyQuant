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

桌面端显示仓位表，手机端显示持仓卡片。「当前仓位」和「历史仓位」分别展示持仓和平仓明细。「订单记录」按时间倒序列出每次开仓、平仓的成交方向、数量、均价、成交额与原因，含当前持仓的开仓单。仓位默认采用同一根 1 分钟线的 Gate 标记价格，可切换为成交收盘价。缺少标记价格时自动使用收盘价并提示。账户权益和收益曲线始终按成交收盘价计算。

仓位价值和未实现盈亏参考 [Gate 仓位价值说明](https://www.gate.com/zh/help/futures/futures/22147/position-value-calculation) 与 [Gate 合约盈亏和收益率说明](https://www.gate.com/zh/help/futures/perpetual/22155/Instructions-of-PNL-Calculation)。杠杆标签显示策略上限，预估保证金使用开仓价值、杠杆上限和模拟手续费计算。预估强平价基于本模拟器的单仓全额权益规则及 0.5% 维持保证金率，仅供理解模拟结果。

## 本地预览

直接打开 [docs/index.html](docs/index.html)，或运行 `python -m http.server 8000 --directory docs`，访问 [本地页面](http://localhost:8000/)。网站使用相对路径和哈希路由，无需前端构建。直接打开文件时使用内置快照，HTTP 页面从 GitHub 读取最新数据。

## 本地常驻模拟

在 Linux 上安装 Python 3.11、Git、flock 和 requirements.txt 中的依赖。提供本仓库或上级目录的私有 research/trial-<编号>/report.json，也可设置 SQ_MODELS 环境变量并使用已发布的策略参数。确认 origin 指向目标仓库、Git 已配置提交身份和非交互写权限。无需 Gate 密钥。

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest -v
./run.sh start
./run.sh status
tail -f .live/live.log
./run.sh stop
```

启动脚本通过 nohup 在后台运行 live.py。文件锁防止重复启动。普通主机关闭终端后仍可运行，重启机器后需再次启动。若运行环境会清理脱离会话的进程，用 `./run.sh wait` 保持启动会话，回收会话也会结束任务。日志按北京时间每日轮转，保留 30 份。启动错误见 .live/console.log。手动运行一次并推送可用 `python3 live.py --once`。

每分钟第 15 秒采集 Gate 的 BTC_USDT 和 ETH_USDT 永续合约最新已收盘分钟线、资金费和标记价格。两个策略使用同一份行情独立记账。UTC 2026-12-20 10:00 前使用归档小时线，至 11:20 使用归档 5 分钟线，此后按分钟检查止盈、止损、强平和权益。每 8 小时使用上个完整小时的信号判断入场和反向退出，跟踪止损逐小时更新。资金费只在结算时段首根行情计入。

每轮从固定起点重放，缓存完整的 1,440 根分钟线。中断恢复后补算漏掉的全部分钟，按最新时点发布一份汇总。行情缺失或策略失败时保留上次完整结果，标记价格单独缺失时提示并改用收盘价。推送失败时下一轮重新检查远端时间，不覆盖较新的数据。最新本地结果保存在 .live/simulation.json。

## GitHub 与页面

- 每个新时点只提交 [live 分支的 simulation.json](https://github.com/JinbaoSite/StrategyQuant/blob/live/simulation.json)。该分支独立于 main，无需切换分支或修改暂存区。仅发布模拟汇总、持仓、交易和曲线。日志、缓存、模型权重不上传。
- [Pages 工作流](.github/workflows/strategyquant-pages.yml) 仅在推送 main 或手动触发时测试并发布 docs/，不定时获取行情或计算策略。部署时内置的 docs/simulation.js 用于初次加载和离线回退。用 `python3 build_site.py --only simulation` 可单独更新内置快照。
- 在线模拟页打开时、每分钟及切回前台时从 GitHub 读取数据。若原始文件缓存滞后则尝试 GitHub Contents API。请求失败保留当前结果，行情超过 3 分钟显示延迟。更新时间是快照实际生成时间，行情截止时间是最近完整分钟的终点。模拟详情使用北京时间，历史回测与 CSV 导出使用 UTC。最近 7 天保留原始采样间隔，更早的曲线按小时展示。
