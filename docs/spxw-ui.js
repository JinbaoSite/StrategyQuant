const spxStrategy={id:'spxw-v6',name:'SPXW 0DTE V6',market:'us',params:{cadence:24}}
const spxKind={P:'Put 价差',C:'Call 价差',IC:'铁鹰'}
const spxStatus={flat:'空仓 · 无信号',missed:'错过窗口或数据缺失',half:'半日休市 · 跳过',cash:'余额不足',no_bid:'无买盘',unsettled:'上笔待结算',open:'持仓待结算',closed:'到期结算'}
const spxLegs=r=>[r.put?'P '+r.put+' / '+(r.put-5):'',r.call?'C '+r.call+' / '+(r.call+5):''].filter(Boolean).join(' · ')
const spxSource=r=>r.source==='model'?'估价回放':r.source==='futu'?'富途盘口':'—'
const spxTime=r=>r.end||r.marked||r.start||Date.parse(r.date+'T21:00:00Z')/1000
function spxStats(paper){
  const rows=paper?window.spxPaper.days:window.spxHistory
  const end=paper?Math.max(window.spxPaper.updatedAt,spxTime(rows.at(-1))):strategies.end
  const start=paper?live.start:Math.max(Date.UTC(2026,0,1)/1000,days?end-days*DAY:0)
  let base=1000,eq=1000,peak=0,dd=0
  const series=[],times=[],trades=[],returns=[]
  for(const r of rows){
    const t=spxTime(r)
    if(t<start){base+=r.pnl||0;continue}
    if(!times.length){series.push(base);times.push(start);eq=peak=base}
    const prev=eq
    if(r.status==='closed'){trades.push(r);eq+=r.pnl}
    if(r.status==='open')eq+=100*(r.credit-(r.mark??r.ask))-r.fee
    series.push(eq);times.push(t);peak=Math.max(peak,eq);dd=Math.max(dd,1-eq/peak)
    returns.push(eq/prev-1)
  }
  if(times.at(-1)<end){times.push(end);series.push(eq)}
  const count=trades.length
  const mean=returns.reduce((a,b)=>a+b,0)/returns.length
  const std=Math.sqrt(returns.reduce((a,b)=>a+(b-mean)**2,0)/(returns.length-1))
  return {s:spxStrategy,start,end,series,times,trades,count,gain:eq/base-1,dd,
    sharpe:std?mean/std*Math.sqrt(252):null,win:count?trades.filter(t=>t.pnl>0).length/count:null}
}
function spxOverview(){
  return `<section class="panel block"><h2>当日到期 · 垂直价差与铁鹰</h2>
   <p>每个完整美股交易日 13:30（美东）判断一次。S 为 SPX 当前点位，A 为 11:30 点位，P 为昨收。U = S × VIX1D 开盘值 ÷ 100 × √(2.5 / 6.5 / 252)。</p>
   ${tiles([['起始资金','1,000 USD'],['卖腿距离','0.4 / 0.6 U'],['保护腿宽度','5 点'],['每日上限','1 组'],['退出','到期结算']])}
   </section><section class="panel block"><h2>交易顺序</h2>
   <p><b>① Call 反转</b>　S − P &gt; U 且 |S − A| ≤ 0.5U，卖 S + 0.4U 附近的 Call。</p>
   <p><b>② Put 顺势</b>　A ≥ P 且 S − A &gt; 0.5U，卖 S − 0.4U 附近的 Put。</p>
   <p><b>③ 震荡铁鹰</b>　以上均不触发，且 |S − P| ≤ 0.5U、|S − A| ≤ 0.35U，卖 S ± 0.6U 附近的 Put 和 Call。</p>
   <p>卖腿取最近的 5 点档，向外买入相距 5 点的保护腿。最大损失为 500 美元减去组合权利金再加费用，余额不足时跳过。</p>
   <small>仅本地模拟。训练使用 2025 年，2026 年已多次用于研究。历史权利金为模型估价。</small></section>`
}
const spxColumns=['美东日期','组合','卖腿 / 买腿','净收点','到期赔付点','手续费 USD','净盈亏 USD','来源']
const spxFields=r=>[r.date,spxKind[r.kind],spxLegs(r),num(r.credit),num(r.payout),r.fee,num(r.pnl),spxSource(r)]
function spxTable(cols,rows){
  return `<div class="tablewrap"><table class="transactions"><thead><tr>${cols.map(k=>'<th>'+k+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map(k=>'<td>'+k+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
}
function spxAccount(m){
  const p=window.spxPaper, open=p.days.find(t=>t.status==='open')
  const subtotal=source=>m.trades.filter(t=>t.source===source).reduce((a,b)=>a+b.pnl,0)
  const last=p.days.at(-1)
  const state=p.checked===last.date?spxStatus[last.status]:p.session==='WHOLE'?'等候美东 13:30 信号':'休市'
  const age=Date.now()/1000-p.updatedAt
  return `<section class="panel block"><h2>模拟账户 · USD</h2>
    <p>${p.checked} 美东 · ${state}　${age>86400?'快照超过 24 小时，请检查采集任务':''}</p>
    ${tiles([['账户权益',num(m.series.at(-1))],['估价回放净利',num(subtotal('model'))],['富途模拟已实现',num(subtotal('futu'))],['已结算费用',num(m.trades.reduce((a,b)=>a+b.fee,0))],['当前仓位',open?spxKind[open.kind]:'空仓']])}
    ${open?`<p>到期 ${open.date} · ${spxLegs(open)} · 1 组 · 开仓 ${num(open.credit)} 点 · 最新卖一 ${num(open.mark??open.ask)} 点 · 最大风险 ${num(open.risk)} USD · 估值时间 ${beijing(open.marked||open.start)} 北京时间</p>`:''}
    <small>12 月 15–18 日为模型估价回放。12 月 21 日起使用富途组合 bid1 模拟卖出，ask1 估值。行情缺失不补成交。SPX 和 VIX1D 来自 Yahoo，收盘结算参考 Cboe。未向券商下单。</small></section>`
}
function spxPerformance(paper){
  const m=chartData=spxStats(paper)
  const list=Object.entries(measures).filter(([k])=>!paper||k!=='sharpe').map(([k,label])=>[label,val(k,m[k]),cls(k,m[k])])
  if(paper)list.splice(2,0,['累计盈亏',num(m.series.at(-1)-1000)+' USD',signClass(m.gain)])
  const rows=[...window.spxPaper.days].reverse()
  const orders=rows.filter(r=>r.start&&['open','closed'].includes(r.status)).flatMap(r=>[
    ...(r.end?[[beijing(r.end),'到期结算',spxLegs(r),num(r.payout),spxSource(r)]]:[]),
    [beijing(r.start),'卖出开仓',spxLegs(r),num(r.credit),spxSource(r)]])
  return `<div class="subheader"><div><h2>${paper?'实时模拟':'历史回测'}</h2><small>${paper?'自 2026-12-15 起 · 快照更新于 '+beijing(m.end)+' 北京时间':date(m.start)+' 至 '+date(m.end-DAY)+' · 2025 训练，2026 估价回测'}</small></div>
    ${paper?'<button class="control" data-action="refresh">检查更新</button>':periodControl()}</div>
    ${paper?spxAccount(m):''}
    <section class="panel block performance">${tiles(list)}
    <h3>累计收益率</h3><div class="plot"><svg role="img" aria-label="SPXW 累计收益率"></svg><div class="tip"></div></div>
    <small>按交易日结算，未平仓时包含最新组合卖一估值。回撤按展示点计算。每笔垂直价差费用 4 美元，铁鹰 8 美元。历史数据缺口与半日市跳过。</small></section>
    <section class="panel ledger"><div class="subheader"><h2>历史仓位 · ${m.count} 笔</h2>${exportTrades(m)}</div>
    ${spxTable(spxColumns,[...m.trades].reverse().map(spxFields))}</section>
    ${paper?`<section class="panel ledger"><div class="subheader"><h2>订单记录 · 每笔一组</h2></div>
      ${spxTable(['北京时间','操作','卖腿 / 买腿','组合点数','来源'],orders)}</section>
      <section class="panel ledger"><div class="subheader"><h2>交易日记录</h2></div>
      ${spxTable(['美东日期','状态','SPX 昨收','11:30','13:30','VIX1D 开盘','组合买一 / 卖一'],rows.map(r=>[r.date,spxStatus[r.status],r.prev??'—',r.a??'—',r.spot??'—',r.vix??'—',r.ask!=null?num(r.bid)+' / '+num(r.ask):'—']))}</section>`:''}`
}
async function refreshSpx(){
  const r=await fetch('./spxw-paper.js?t='+Date.now(),{cache:'no-store',signal:AbortSignal.timeout(10000)})
  const txt=(await r.text()).trim(),prefix='window.spxPaper='
  if(!r.ok||!txt.startsWith(prefix)||!txt.endsWith(';'))throw Error('SPXW snapshot unavailable')
  const next=JSON.parse(txt.slice(prefix.length,-1))
  if(!Array.isArray(next.days)||!next.days.length||!Number.isFinite(next.updatedAt))throw Error('invalid SPXW data')
  if(next.updatedAt<=window.spxPaper.updatedAt)return false
  window.spxPaper=next
  return true
}
