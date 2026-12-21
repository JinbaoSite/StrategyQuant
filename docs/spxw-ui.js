const spxStrategy={id:'spxw-v6',name:'SPXW 0DTE V6',market:'us',params:{cadence:24}}
const spxKind={P:'Put 价差',C:'Call 价差',IC:'铁鹰'}
const spxStatus={flat:'空仓 · 无信号',missed:'错过窗口或数据缺失',half:'半日休市 · 跳过',cash:'余额不足',no_bid:'无买盘',unsettled:'上笔待结算',open:'持仓待结算',closed:'到期结算'}
const spxLegs=r=>[r.put?'P '+r.put+' / '+(r.put-5):'',r.call?'C '+r.call+' / '+(r.call+5):''].filter(Boolean).join(' · ')
const spxSource=r=>r.source==='model'?'估价回放':r.source==='futu'?'富途盘口':'—'
const spxTime=r=>r.end||r.marked||r.start||r.tape||r.recorded||Date.parse(r.date+'T21:00:00Z')/1000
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
    if(paper)for(const [ts,,ask] of r.marks||[]){
      if(ts>=t)continue
      const mark=prev+100*(r.credit-ask)-r.fee
      series.push(mark);times.push(ts);peak=Math.max(peak,mark);dd=Math.max(dd,1-mark/peak)
    }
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
let spxTab='current', spxFilter='all', spxMonth=''
const spxMoney=n=>'<span class="'+signClass(n)+'">'+signed(n)+num(n||0)+'</span>'
const spxDate=t=>new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(t*1000)
function spxHeartbeat(){
  const p=window.spxPaper
  const old=!p.heartbeat||Date.now()/1000-p.heartbeat>600
  const state=old?(p.heartbeat?'检查延迟':'尚无分钟记录'):!p.healthy?'行情异常':({pre:'盘前',open:'交易中',post:'已收盘',closed:'休市',half:'半日市跳过',calendar:'日历待更新'}[p.market]||'待确认')
  return `<div class="flex"><span class="time"><i class="dot ${old||!p.healthy?'stale':''}"></i>${state}${p.heartbeat?' · 检查于 '+beijing(p.heartbeat)+' 北京时间':''}</span>
    <button class="square" data-action="refresh" title="检查更新" aria-label="检查更新">${icon('refresh',16)}</button></div>`
}
function spxHelp(){
  modal('SPXW 模拟账户',`<dl><dt>账户与计价</dt><dd>初始 1,000 USD。权益包含已结算盈亏和未平仓组合按最新卖一回购的估算盈亏，已扣模拟费用。垂直价差 4 美元，铁鹰 8 美元，每点 100 美元。最大风险按 500 美元减收取权利金再加费用计算。</dd>
    <dt>运行与行情</dt><dd>任务每分钟检查一次，网页约每 5 分钟收到快照。任务时间和盘口时间分开记录。美东 13:30 仅尝试一组，以富途组合买一模拟卖出。盘中未获得新报价时沿用上一笔并显示时间。组合到期后等待 Cboe 收盘参考值。</dd>
    <dt>交易记录</dt><dd>日期和时间按美东展示。组合成交和现金结算各列一条，结算金额未扣开仓费用。2026 年 12 月 15–18 日为模型估价回放，之后的盘口模拟没有向券商发单。</dd></dl>`)
}
function spxDetails(r){
  const legs=[]
  for(const [type,k,d] of [['Put',r.put,-5],['Call',r.call,5]]){
    if(k)legs.push(['卖出',type,k],['买入',type,k+d])
  }
  modal('SPXW · '+r.date,`<dl>
    <dt>${spxKind[r.kind]||'交易日'} · ${spxStatus[r.status]}</dt>
    <dd>${legs.map(([action,cp,k])=>`<div class="spx-leg"><b class="${action==='卖出'?'loss':'gain'}">${action}</b><span>SPXW ${r.date.slice(2).replaceAll('-','')} ${k} ${cp}</span><b>1 张</b></div>`).join('')||'未建立组合'}</dd>
    ${r.start?`<dt>组合明细 · 美东时间</dt><dd>开仓 ${spxDate(r.start)} · ${spxSource(r)}<br>组合净收 ${num(r.credit)} 点 · 费用 ${num(r.fee)} USD<br>最大风险 ${num(r.risk)} USD${r.end?'<br>到期 '+spxDate(r.end)+' · SPX '+num(r.close)+'<br>赔付 '+num(r.payout*100)+' USD · 净盈亏 '+spxMoney(r.pnl)+' USD':''}</dd>`:''}
    ${r.spot?`<dt>入场判断</dt><dd>昨收 ${num(r.prev)} · 11:30 指数 ${num(r.a)}<br>13:30 指数 ${num(r.spot)} · 波动尺度 ${num(r.unit)}<br>VIX1D 开盘 ${num(r.vix)}</dd>`:''}
    ${r.quoted?`<dt>富途盘口 · 美东时间</dt><dd>开仓参考 ${spxDate(r.quoted)} · ${num(r.bid)} / ${num(r.ask)}${r.marked?'<br>最后估值 '+spxDate(r.marked)+' · '+num(r.markBid)+' / '+num(r.mark):''}</dd>`:''}</dl>`)
}
function spxRecords(tab){
  const all=[...window.spxPaper.days].reverse()
  const closed=all.filter(r=>r.status==='closed')
  const orders=all.filter(r=>r.status==='closed'||r.status==='open').flatMap(r=>r.end?[{...r,exit:true},r]:[r])
  const rows={current:all.filter(r=>r.status==='open'),closed,orders,days:all}
  const head={
    current:['组合 / 到期日','持仓','开仓净收','最新卖一','最大风险','浮动盈亏','盘口时间'],
    closed:['组合 / 到期日','开仓时间','净收点数','到期赔付','手续费','净盈亏','来源'],
    orders:['组合 / 到期日','成交时间','操作','数量','成交点数','金额 USD','来源'],
    days:['交易日','状态','SPX 昨收','11:30 指数','13:30 指数','VIX1D 开盘','净盈亏']
  }
  const subtitle={current:'当前仓位',closed:'历史仓位',orders:'交易记录',days:'交易日记录'}
  const filtered=rows[tab].filter(r=>(spxFilter==='all'||r.kind===spxFilter)&&(!spxMonth||r.date.startsWith(spxMonth)))
  const fields=r=>{
    const amount=r.exit?r.payout:r.credit
    const tag=`<span class="spx-source ${r.source==='futu'?'real':''}">${spxSource(r)}</span>`
    const name=`<b>SPXW　${spxKind[r.kind]}</b><small>${r.date}　${spxLegs(r)}</small>`
    const fmt=v=>v==null?'—':num(v)
    if(tab==='current')return [name,'1 组',fmt(r.credit),fmt(r.mark??r.ask),fmt(r.risk),spxMoney((r.credit-(r.mark??r.ask))*100-r.fee),spxDate(r.marked||r.start).slice(-5)]
    if(tab==='closed')return [name,spxDate(r.start).slice(-5),fmt(r.credit),fmt(100*r.payout),fmt(r.fee),spxMoney(r.pnl),tag]
    if(tab==='orders')return [name,spxDate(r.exit?r.end:r.start).slice(-5),r.exit?'到期结算':'卖出开仓','1 组',fmt(amount),spxMoney((r.exit?-100:100)*amount),tag]
    return ['<b>'+r.date+'</b><small>'+(spxKind[r.kind]||'无交易')+'</small>',spxStatus[r.status],fmt(r.prev),fmt(r.a),fmt(r.spot),fmt(r.vix),r.pnl==null?'—':spxMoney(r.pnl)]
  }
  const tabs=Object.keys(rows).map(k=>`<button data-action="spx-tab" data-key="${k}" aria-pressed="${tab===k}">${subtitle[k]} <span>${rows[k].length}</span></button>`).join('')
  const opts=(obj,v)=>Object.entries(obj).map(([key,name])=>`<option value="${key}" ${key===v?'selected':''}>${name}</option>`).join('')
  const months=Object.fromEntries(all.map(r=>[r.date.slice(0,7),r.date.slice(0,7)]))
  const filters=tab==='current'?'':`<div class="spx-tools"><select id="spx-month" aria-label="交易月份">${opts({'':'全部月份',...months},spxMonth)}</select>
    <select id="spx-kind" aria-label="组合类型">${opts({all:'全部组合',...spxKind},spxFilter)}</select>
    <small>${filtered.length} 条 · 美东时间</small>
    <button class="control" data-action="spx-csv" ${filtered.length?'':'disabled'} title="导出当前列表" aria-label="导出 CSV">${icon('download',15)}<span>导出 CSV</span></button></div>`
  const table=filtered.length?`<div class="tablewrap"><table class="transactions spx-table"><thead><tr>${head[tab].map(h=>'<th>'+h+'</th>').join('')}</tr></thead>
    <tbody>${filtered.map(r=>`<tr data-spx-date="${r.date}">${fields(r).map((v,i)=>`<td data-label="${head[tab][i]}">${i?v:`<button data-action="spx-row" data-key="${r.date}">${v}</button>`}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:
    `<div class="no-position">${icon('model',26)}${tab==='current'?'暂无持仓':'没有匹配的记录'}</div>`
  return `<div class="position-tools"><div class="position-tabs">${tabs}</div></div>${filters}${table}`
}
function spxAccount(m){
  const p=window.spxPaper, last=p.days.at(-1)
  const subtotal=source=>m.trades.filter(t=>t.source===source).reduce((a,b)=>a+b.pnl,0)
  const eq=m.series.at(-1)
  const fees=p.days.reduce((a,r)=>a+(['open','closed'].includes(r.status)?r.fee:0),0)
  const stats=[['账户权益',eq],['初始资金',1000],['估价回放净利',subtotal('model')],['富途模拟已实现',subtotal('futu')],['累计手续费',fees]]
  const state=!p.heartbeat||Date.now()/1000-p.heartbeat>600?'等待任务更新':p.checked===last.date?spxStatus[last.status]:p.session==='WHOLE'?'等待 13:30 信号':'休市'
  const latest=p.days.findLast(r=>r.quoted)
  return `<section class="panel account spx-account">
    <div class="account-head"><h2>模拟账户 <small>USD</small></h2><button data-action="spx-help">${icon('help',15)}仓位说明</button></div>
    <dl class="balances">${stats.map(([label,v],i)=>`<div><dt>${label}</dt><dd class="${i===2||i===3?signClass(v):''}">${num(v)}</dd></div>`).join('')}</dl>
    ${spxRecords(spxTab)}
    <div class="pos-foot"><span>${icon('clock',14)}${p.checked} 美东 · ${state}</span><span>${latest?'最近组合报价 '+spxDate(latest.marked||latest.quoted)+' 美东':'尚无富途模拟成交'} · 12 月 15–18 日为估价回放</span></div></section>`
}
function spxAction(action,key){
  if(action==='spx-help')return spxHelp()
  if(action==='spx-row')return spxDetails(window.spxPaper.days.find(r=>r.date===key))
  if(action==='spx-csv'){
    const data=Array.from(document.querySelectorAll('.spx-table tr'),tr=>Array.from(tr.cells,c=>c.innerText.replaceAll('\n',' ').trim()))
    return download(data,'SPXW-'+spxTab)
  }
  if(action==='spx-tab'){spxTab=key;spxFilter='all';spxMonth=''}
  $('.spx-account').outerHTML=spxAccount(chartData)
}
document.addEventListener('change',e=>{
  if(e.target.id==='spx-kind')spxFilter=e.target.value
  else if(e.target.id==='spx-month')spxMonth=e.target.value
  else return
  spxAction('filter')
})
function spxPerformance(paper){
  const m=chartData=spxStats(paper)
  const list=Object.entries(measures).filter(([k])=>!paper||k!=='sharpe').map(([k,label])=>[label,val(k,m[k]),cls(k,m[k])])
  if(paper)list.splice(2,0,['累计盈亏',num(m.series.at(-1)-1000)+' USD',signClass(m.gain)])
  return `<div class="subheader"><div><h2>${paper?'实时模拟':'历史回测'}</h2><small>${paper?'自 2026-12-15 起 · 快照更新于 '+beijing(m.end)+' 北京时间':date(m.start)+' 至 '+date(m.end-DAY)+' · 2025 训练，2026 估价回测'}</small></div>
    ${paper?spxHeartbeat():periodControl()}</div>
    ${paper?spxAccount(m):''}
    <section class="panel block performance">${tiles(list)}
    <h3>累计收益率</h3><div class="plot"><svg role="img" aria-label="SPXW 累计收益率"></svg><div class="tip"></div></div>
    <small>按交易日结算，未平仓时包含最新组合卖一估值。回撤按展示点计算。每笔垂直价差费用 4 美元，铁鹰 8 美元。历史数据缺口与半日市跳过。</small></section>
    ${paper?'<p class="note">每分钟检查，持仓按富途组合卖一估值。指数信号来自 Yahoo，结算参考 Cboe。模拟交易不会向券商发单。</p>':`<section class="panel ledger"><div class="subheader"><h2>历史仓位 · ${m.count} 笔</h2>${exportTrades(m)}</div>
    ${spxTable(spxColumns,[...m.trades].reverse().map(spxFields))}</section>`}`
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
