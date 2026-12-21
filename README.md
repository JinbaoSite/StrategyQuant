# StrategyQuant

[打开策略排行榜](https://jinbaosite.github.io/StrategyQuant/) · [查看发布记录](https://github.com/JinbaoSite/StrategyQuant/actions/workflows/strategyquant-pages.yml)

排行榜展示「动态仓位控制」和「非对称止盈」。两个策略都属于加密货币市场，交易 BTC 和 ETH 永续合约。市场筛选支持加密货币和美股，美股收录 [SPXW 0DTE V6](https://jinbaosite.github.io/StrategyQuant/#/paper/spxw-v6/paper)。首页默认按最近 90 个回测日的收益率排序，支持切换区间、按回撤和夏普比率等指标排序、筛选及 CSV 导出。

![策略排行榜](StrategyQuant-preview.png)

## SPXW 0DTE V6

独立 1,000 USD 模拟账本。历史榜仅用 2026 年 V6 模型估价回测至 12 月 13 日，2025 年用于训练。按日末权益计算，夏普按 252 日年化。模拟自美东 2026-12-15 起，15–18 日按研究数据回放，页面单列这部分净利。美股期权和加密货币的样本区间、币种和行情频率不同。

12 月 21 日起，由本机只读行情进程执行。OpenD 127.0.0.1:11111 提供美股交易日、SPY 行情时效检查及组合盘口。指数快照不受支持，使用 Yahoo SPX 的 11:25 和 13:25 五分钟 K 线收盘及 VIX1D 的 09:30 开盘，Cboe SPX 日线提供昨收及到期收盘参考。美东 13:30 这一分钟内确认组合 bid1，sell credit，1 组，垂直和铁鹰分别收取 4 和 8 美元模拟费用。无买盘、半日市、超时、资金不足或上一笔未结算均跳过。不使用单腿拼价，不提交订单。持仓期间每 5 分钟更新组合 ask1 估值，16:10 起每 5 分钟检查收盘，未公布时保留仓位。仅记录最新浮动估值，结算后只保留日末权益。错过时点不按模型补仓。

- 需另装 futu-api 并运行 OpenD。使用 `./spxw.sh start` 在常驻主机启动并按变化发布，`./spxw.sh status` 查看状态，`./spxw.sh stop` 单独停止。若机器重启需重新启动两个任务。仅本地运行用 `./spxw.sh local`，无发布权限时使用 `python3 spxw_live.py --export` 导出快照。
- 任务独立于 Gate。账本为 .live/spxw.json，日志为 .live/spxw.log。只更新 docs/spxw-paper.js，推送非强制，遇到并发提交自动重试。spxw_seed.py 只在有研究输入的工作区用于重建历史榜和首次估价记录。历史日历缺口与半日交易保持原回测口径。

## 加密货币策略详情

- **策略概览** 展示信号、入场、仓位控制和平仓流程，保留原始试验编号。
- **历史回测** 展示权益变化、区间指标和逐笔平仓记录。UTC 回测日期为 2025-01-01 至 2026-12-13。
- **实时模拟** 使用 Gate 公开行情，从 2026-12-15 00:00 UTC 起为各策略独立模拟 1,000 USDT 的账户。展示权益、持仓、止盈止损和已平仓记录，不连接交易账户。

回测区间曾用于筛选策略。历史回测和模拟结果均不代表未来收益。区间回撤按小时收盘权益计算，原报告全期回撤和模拟账户回撤包含盘中估算。胜率按区间内平仓的完整交易计算。夏普比率按 365 天年化，无风险利率设为 0。

### 模拟账户与仓位

桌面端显示仓位表，手机端显示持仓卡片。「当前仓位」和「历史仓位」分别展示持仓和平仓明细。「订单记录」按时间倒序列出每次开仓、平仓的成交方向、数量、均价、成交额与原因，含当前持仓的开仓单。仓位默认采用同一根 1 分钟线的 Gate 标记价格，可切换为成交收盘价。缺少标记价格时自动使用收盘价并提示。账户权益和收益曲线始终按成交收盘价计算。

仓位价值和未实现盈亏参考 [Gate 仓位价值说明](https://www.gate.com/zh/help/futures/futures/22147/position-value-calculation) 与 [Gate 合约盈亏和收益率说明](https://www.gate.com/zh/help/futures/perpetual/22155/Instructions-of-PNL-Calculation)。杠杆标签显示策略上限，预估保证金使用开仓价值、杠杆上限和模拟手续费计算。预估强平价基于本模拟器的单仓全额权益规则及 0.5% 维持保证金率，仅供理解模拟结果。

## 本地预览

直接打开 [docs/index.html](docs/index.html)，或运行 `python -m http.server 8000 --directory docs`，访问 [本地页面](http://localhost:8000/)。网站使用相对路径和哈希路由，无需前端构建。直接打开文件时使用内置快照，HTTP 页面从 GitHub 读取最新数据。

## Gate 本地常驻模拟

在 Linux 上安装 Python 3.11、Git、flock 和 requirements.txt 中的依赖。提供本仓库或上级目录的私有 research/trial-<编号>/report.json，也可设置 SQ_MODELS 环境变量并使用已发布的策略参数。确认 origin 指向目标仓库、Git 已配置提交身份和非交互写权限。无需 Gate 密钥。

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest -v
./run.sh start
./run.sh status
tail -f .live/live.log
./run.sh stop
```

启动脚本通过 nohup 在后台运行 live.py。文件锁防止重复启动。普通主机关闭终端后仍可运行，重启机器后需再次启动。若运行环境会清理脱离会话的进程，用 `./run.sh wait` 保持启动会话，回收会话也会结束任务。日志按北京时间每日轮转，保留 30 份。启动错误见 .live/console.log。手动执行一轮并按相同的 5 分钟规则检查发布可用 `python3 live.py --once`。

每分钟第 15 秒采集 Gate 的 BTC_USDT 和 ETH_USDT 永续合约最新已收盘分钟线、资金费和标记价格。两个策略使用同一份行情独立记账。UTC 2026-12-20 10:00 前使用归档小时线，至 11:20 使用归档 5 分钟线，此后按分钟检查止盈、止损、强平和权益。每 8 小时使用上个完整小时的信号判断入场和反向退出，跟踪止损逐小时更新。资金费只在结算时段首根行情计入。

每轮从固定起点重放，缓存完整的 1,440 根分钟线。中断恢复后补算漏掉的全部分钟，按最新时点发布一份汇总。行情缺失或策略失败时保留上次完整结果，标记价格单独缺失时提示并改用收盘价。推送失败时下一轮重新检查远端时间，不覆盖较新的数据。最新本地结果保存在 .live/simulation.json。

## GitHub 与页面

- 本地每分钟计算，按整点后的 00、05、10 … 55 分钟向 [main 分支](https://github.com/JinbaoSite/StrategyQuant/commits/main/) 发布。每个 5 分钟时段最多一次，首轮或失败恢复时补发当前时段最新结果。发布在单独的线程执行。即使 GitHub 暂时不可用，本地仍按分钟运行。
- 每次只更新 [docs/simulation.js](docs/simulation.js)。快照保留中间每分钟的权益点和成交记录。发布程序以远端 main 为基础，用临时 Git 暂存区生成提交，常规推送，遇到并发变更时下轮重新读取远端。仅当工作区跟踪文件干净且本地 main 与发布前远端一致时，自动快进本地分支。日志、缓存和模型权重不上传。旧 live 分支仅供查阅历史。
- [Pages 工作流](.github/workflows/strategyquant-pages.yml) 由 main 推送或手动操作触发。仅更新模拟快照时直接部署 docs/，其他代码更新会先执行测试。GitHub 上没有定时任务。
- 在线模拟页直接读取同站的 simulation.js。打开、切回前台及每分钟检查一次，部署和缓存可能造成短暂延迟。请求失败时保留当前快照，行情超过 10 分钟显示延迟。更新时间为实际生成时间，行情截止时间为最后一个完整分钟的终点。模拟详情使用北京时间，历史回测与 CSV 导出使用 UTC。最近 7 天保留原始采样间隔，更早的曲线按小时展示。
