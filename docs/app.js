const $ = selector => document.querySelector(selector)
const main = $('main')
const dialog = $('#dialog')
const DAY = 86400
const markets = {all:'全部市场', crypto:'加密货币', us:'美股'}
const periods = {30:'近 30 天',90:'近 90 天',180:'近 180 天',365:'近 1 年',0:'全部'}
const measures = {gain:'收益率', dd:'最大回撤', sharpe:'夏普比率', win:'胜率', count:'交易次数'}
const sections = {overview:['diagram','策略概览'], history:['chart','历史回测'], paper:['pulse','实时模拟']}
const pages = {rank:['trophy','策略排行'], paper:['pulse','实盘模拟']}
const items = [...strategies.items,spxStrategy]
let live = window.simulation
let page, selected, section, chartData
let days = 90
let state
const newState = () => ({market:'all', q:'', sort:'gain', direction:-1, limit:0, cadence:0})
const states = Object.fromEntries(Object.keys(pages).map(k=>[k,newState()]))
$('#help').innerHTML = icon('help',17)+'<span>指标说明</span>'

const date = t => new Date(t*1000).toISOString().slice(0,10)
const stamp = t => new Date(t*1000).toISOString().slice(0,16).replace('T',' ')
const num = (n,d=2) => n.toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d})
const percent = n => num(100*n)+'%'
const signed = n => n>0?'+':''
const signClass = n => n<0?'loss':n>0?'gain':''
const val = (key,n) => n==null?'—':key==='gain'?signed(n)+percent(n):key==='dd'?(n?'-':'')+percent(n):
  key==='win'?percent(n):key==='count'?String(n):num(n)
const cls = (key,n) => key==='gain'?signClass(n):key==='dd'&&n?'loss':''
let timer
function notify(msg){
  $('#message').textContent = msg
  $('#message').classList.add('show')
  clearTimeout(timer)
  timer=setTimeout(()=>$('#message').classList.remove('show'),2500)
}

function metrics(s, paper=false){
  if(s===spxStrategy)return spxStats(paper)
  const source = paper?live.items[s.id]:s
  const series = paper||!days?source.series:s.series.slice(-days*4-1)
  const end = paper?live.end:strategies.end
  const step = paper?(live.interval||3600):21600
  const start = paper?live.start:end-(series.length-1)*step
  const times = paper && live.times ? live.times : series.map((_,i)=>start+i*step)
  const trades = source.trades.filter(t=>t.end>=start)
  const daily = series.filter((_,i)=>times[i]%DAY===0)
  const returns = daily.slice(1).map((v,i)=>v/daily[i]-1)
  const mean = returns.reduce((a,b)=>a+b,0)/returns.length
  const std = Math.sqrt(returns.reduce((a,v)=>a+(v-mean)**2,0)/(returns.length-1))
  const count = trades.length
  return {s,series,start,end,times,trades,count, gain:series.at(-1)/series[0]-1,
    dd:paper?source.drawdown:s.drawdowns[days], sharpe:std?mean/std*Math.sqrt(365):null,
    win:count?trades.filter(t=>t.pnl>0).length/count:null}
}
function filtered(){
  const {market,q,cadence,limit,sort,direction}=state
  return items.filter(s=>(market==='all'||s.market===market)
      &&(!cadence||s.params.cadence===cadence)
      &&(s.name+' '+s.id+' '+markets[s.market]+' '+s.params.cadence+'h').toLowerCase().includes(q.trim().toLowerCase()))
    .map(s=>metrics(s,page==='paper')).filter(m=>!limit||m.dd<=limit/100)
    .sort((a,b)=>a[sort]==null?Number(b[sort]!=null):b[sort]==null?-1:
      (a[sort]-b[sort])*direction || b.gain-a.gain)
}
function spark(m){
  const w=160,h=42
  const a=m.series, min=Math.min(...a), diff=Math.max(...a)-min
  const points = []
  // Preserve the extrema of each pixel bucket.
  const bucket = Math.max(1,Math.ceil(a.length/(w*.65)))
  for(let i=0;i<a.length;i+=bucket){
    const chunk = a.slice(i,i+bucket)
    const lo = i+chunk.indexOf(Math.min(...chunk)), hi=i+chunk.indexOf(Math.max(...chunk))
    points.push(Math.min(lo,hi))
    if(lo!==hi) points.push(Math.max(lo,hi))
  }
  points.unshift(0)
  points.push(a.length-1)
  const d=points.map(i=>(w*(m.times[i]-m.start)/(m.end-m.start)).toFixed(1)+','+(diff?h-5-(h-10)*(a[i]-min)/diff:h/2).toFixed(1)).join(' ')
  const id='curve-'+m.s.id
  return `<svg aria-hidden="true" class="spark ${signClass(m.gain)}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".27"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <polygon points="0,${h} ${d} ${w},${h}" fill="url(#${id})"/>
    <polyline points="${d}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" vector-effect="non-scaling-stroke"/></svg>`
}
function avatar(s){
  if(s===spxStrategy)return '<span class="avatar" style="color:var(--accent);background:#e1f5ef">'+icon('model',22)+'</span>'
  const [glyph,color] = s.id==='drawdown-caps'?['shield','blue']:['bolt','orange']
  return `<span class="avatar ${color}">${icon(glyph,22)}</span>`
}
function target(s){
  return '#/'+page+'/'+s.id+'/'+(page==='paper'?'paper':'overview')
}
function periodControl(){
  return `<div class="periods" aria-label="回测区间">${[30,90,180,365,0].map(d=>`<button data-action="period" data-days="${d}" aria-pressed="${d===days}">${periods[d]}</button>`).join('')}</div>`
}
const beijing = t => stamp(t+8*3600)
function liveTime(){
  const stale = Date.now()/1000-live.end>600
  const updated = live.updatedAt ? '更新于 '+beijing(live.updatedAt) : '数据截至 '+beijing(live.end)
  return `<span class="time">Gate · <i class="dot ${stale?'stale':''}"></i>${stale?'行情延迟 · ':''}${updated} 北京时间</span><button class="square" data-action="refresh" aria-label="检查更新" title="检查更新">${icon('refresh',16)}</button>`
}
function leaderboard(){
  const paper=page==='paper'
  main.innerHTML=`<div class="titlebar">
    <div class="title"><h1>${paper?'实盘模拟':'策略排行榜'}</h1>
    ${paper?liveTime():'<span class="time">'+icon('clock',15)+'回测截至 '+date(strategies.end-DAY)+'</span>'}</div>
    ${paper?'<span class="time">独立本金 1,000 · 加密货币 USDT / 美股 USD · 美股含估价回放</span>':periodControl()}
    </div>
    <section class="panel ranking">
      <div class="toolbar">
        <div class="markets" aria-label="市场筛选">${Object.entries(markets).map(([k,label])=>`<button data-action="market" data-market="${k}">${label}${k==='all'?'<small>'+items.length+'</small>':''}</button>`).join('')}</div>
        <div class="tools"><label class="search">${icon('search')}<input type="search" placeholder="搜索策略" aria-label="搜索策略"><kbd>/</kbd></label>
        <button class="control" data-action="filter">${icon('filter',16)}筛选</button>
        <button class="control export" data-action="export" title="导出 CSV" aria-label="导出 CSV">${icon('download')}</button></div>
      </div>
      <div id="results"></div>
    </section>`
  $('input[type=search]').value=state.q
  updateList()
}
function updateList(){
  const list=filtered(), paper=page==='paper'
  document.querySelectorAll('[data-market]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.market===state.market))
  $('[data-action=filter]').classList.toggle('applied',!!(state.limit||state.cadence))
  $('[data-action=export]').disabled=!list.length
  if(!list.length){
    const emptyMarket=state.market!=='all'&&!items.some(s=>s.market===state.market)
    const message=emptyMarket?'暂无'+markets[state.market]+'策略':'没有匹配的策略'
    $('#results').innerHTML=`<div class="empty" role="status">${icon(emptyMarket?'chart':'search',30)}<h3>${message}</h3>
      <button class="control" data-action="reset">${emptyMarket?'查看全部市场':'清空筛选'}</button></div>`
    return
  }
  const columns=Object.keys(measures).filter(k=>!paper||k!=='sharpe')
  const heads = columns.map(k=>{
    const dir=state.sort===k?(state.direction===1?'up':'down'):'sort'
    return `<th class="metric-${k}" aria-sort="${dir==='up'?'ascending':dir==='down'?'descending':'none'}"><button data-action="sort" data-key="${k}">${measures[k]}${icon(dir,14)}</button></th>`
  }).join('')
  const rows=list.map((m,i)=>{
    const s=m.s
    const p=live.items[s.id]
    return `<tr data-href="${target(s)}"><td>${i+1}</td>
      <td><a class="identity" href="${target(s)}">${avatar(s)}<div><strong>${s.name}</strong><small><span class="mobile-market">${markets[s.market]} · </span>${s===spxStrategy?(paper?'富途 · 含回放':'美股期权 · 估价'):'BTC / ETH · '+s.params.cadence+'H'}</small></div></a></td>
      <td class="market"><span class="tag ${s.market}">${markets[s.market]}</span></td>
      ${paper?`<td class="position">${s===spxStrategy?(spxKind[window.spxPaper.days.find(t=>t.status==='open')?.kind]||'空仓'):p.qty?p.position+(p.qty>0?' 多':' 空'):'空仓'}</td>`:''}
      ${columns.map(k=>`<td class="metric-${k} ${cls(k,m[k])}">${val(k,m[k])}</td>`).join('')}
      <td class="curve">${spark(m)}</td></tr>`
  }).join('')
  $('#results').innerHTML=`<div class="tablewrap"><table class="board"><thead><tr><th>排名</th><th>策略名称</th><th class="market">市场</th>${paper?'<th class="position">持仓</th>':''}${heads}<th class="curve">收益走势</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`
}

function detail(){
  const s=selected
  main.innerHTML=`<a class="breadcrumb" href="#/${page}">${icon('back',16)} 返回${page==='rank'?'策略排行榜':pages[page][1]}</a>
    <div class="detailtitle"><div class="identity">${avatar(s)}<div><h1>${s.name}</h1>
    <small>${markets[s.market]}<b>·</b>${s===spxStrategy?'SPXW · 当日到期 · 每日':'BTC / ETH 永续 · '+s.params.cadence+'H'}<b>·</b>${s.id}</small></div></div></div>
    <div class="tabs">${Object.entries(sections).map(([k,[glyph,label]])=>`<a href="#/${page}/${s.id}/${k}" ${section===k?'aria-current="page"':''}>${icon(glyph)}${label}</a>`).join('')}</div>
    ${s===spxStrategy?(section==='overview'?spxOverview():spxPerformance(section==='paper')):section==='overview'?overview(s):performance(s,section==='paper')}`
  if(chartData) drawChart()
  if(section==='overview'&&s!==spxStrategy){
    const flow=$('.flow')
    flow.scrollLeft=(flow.scrollWidth-flow.clientWidth)/2
  }
}
function tiles(pairs){
  return `<div class="tiles">${pairs.map(([title,value,c=''])=>`<div><span>${title}</span><strong class="${c}">${value}</strong></div>`).join('')}</div>`
}
function strategyFlow(s){
  const p=s.params
  const label=(x,y,value)=>`<text x="${x}" y="${y}">${value}</text>`
  function node(x,y,shape,title,subtitle=''){
    const outlines={
      start:'<rect x="-118" y="-22" width="236" height="44" rx="22"/>',
      data:'<polygon points="-180,-31 200,-31 180,31 -200,31"/>',
      process:'<rect x="-163" y="-32" width="326" height="64" rx="4"/>',
      decision:'<polygon points="0,-48 136,0 0,48 -136,0"/>'
    }
    return `<g transform="translate(${x} ${y})" class="${shape}">${outlines[shape]}
      ${label(0,subtitle?-6:6,title)}${subtitle?label(0,17,subtitle):''}</g>`
  }
  return `<div class="flow" tabindex="0" role="region" aria-label="策略流程图，可横向滚动">
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 778" role="img" aria-labelledby="flow-title flow-desc">
      <title id="flow-title">${s.name}执行流程</title>
      <desc id="flow-desc">每分钟读取收盘数据。空仓时在决策点判断入场，有仓位时检查退出，结算后继续下一周期。</desc>
      <defs><marker id="flow-arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
        <path d="M0 0L8 4L0 8Z" fill="var(--muted)"/></marker></defs>
      <g fill="none" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#flow-arrow)">
        <path d="M480 49V74"/><path d="M480 136V157"/>
        <path d="M344 205H231V265"/><path d="M616 205H712V281"/>
        <path d="M95 313H24V725H317"/><path d="M231 361V399"/>
        <path d="M712 345V399"/><path d="M394 431H549"/>
        <path d="M712 463V493"/><path d="M576 541H231V594"/>
        <path d="M712 589V606"/><path d="M231 658V682H400V693"/>
        <path d="M712 670V682H560V693"/>
        <path d="M643 725H932V105H670"/>
      </g>
      <g class="branch">
        ${label(290,194,'否 · 空仓')}${label(674,194,'是 · 持仓')}
        ${label(59,301,'否')}${label(251,385,'是')}
        ${label(416,529,'否 · 继续持仓')}${label(734,602,'是')}
        ${label(835,93,'下一根 1 分钟线')}
      </g>
      ${node(480,27,'start','启动或恢复账户')}
      ${node(480,105,'data','读取 BTC、ETH 已收盘行情','使用上一完整小时的模型与动量分数')}
      ${node(480,205,'decision','已有持仓？')}
      ${node(231,313,'decision',p.cadence+' 小时决策点且','|分数| > '+p.threshold+'？')}
      ${node(231,431,'process','选择信号最强的合约开多或开空','风险预算 '+num(100*p.risk,0)+'% · 杠杆上限 '+p.leverage+'×')}
      ${node(712,313,'process','结算资金费，检查开盘退出条件','跳空、持仓满 '+p.duration+' 小时或决策点反向')}
      ${node(712,431,'process','检查强平、止损和止盈条件','初始止损 1R · 多单 '+p.reward+'R · 空单 '+(p.short_reward||p.reward)+'R')}
      ${node(712,541,'decision','触发退出条件？')}
      ${node(231,626,'process','小时结束时收紧跟踪止损','按 '+p.trail+' 倍 ATR 更新，其他时段沿用原值')}
      ${node(712,638,'process','平仓结算','记录退出原因和净盈亏')}
      ${node(480,725,'process','更新账户权益和回撤','记录本期订单与仓位')}
    </svg></div>`
}

function overview(s){
  const p=s.params, weight=Math.round(100*p.blend)
  const factors={trend:'动量',breakout:'通道位置',pullback:'动量与 6 小时回调'}
  const model=s.model==='组合模型'?'岭回归和方向分类器组成的模型':s.model+'模型'
  const input=weight===100?`直接采用${model}对未来 ${p.horizon} 小时的预测分数`:
    `将${model}对未来 ${p.horizon} 小时的预测分数与 ${s.window} 小时${factors[p.style]}信号加权，模型权重为 ${weight}%`
  const extra=p.bucket_size?`同方向上一笔亏损时，下一次该方向开仓量缩至原来的 ${p.bucket_size*100}%。`:''
  return `<section class="panel block"><h2>策略描述</h2>
    <p>每 ${p.cadence} 小时评估一次 BTC 和 ETH 的 USDT 永续合约。${input}。空仓时选择绝对分数更高的合约，分数超过 ${p.threshold} 做多，低于 −${p.threshold} 做空，否则等待下次评估。</p>
    <p>初始止损距离为 ${p.stop_atr} 倍 ATR，限制在入场价的 0.3% 至 20% 之间。仓位受单笔风险预算和杠杆上限约束，账户回撤时按比例缩仓。${extra}${p.eth_short_size?'ETH 空单再乘以 '+p.eth_short_size+'。':''}${p.trail?'每小时以 '+p.trail+' 倍 ATR 更新跟踪止损。':''}价格触及保护价、持仓到期或决策时出现反向强信号时平仓。</p>
    ${tiles([['决策周期',p.cadence+' 小时'],['杠杆上限',p.leverage+'×'],['最长持仓',p.duration+' 小时'],['多单止盈',p.reward+'R'],['空单止盈',(p.short_reward||p.reward)+'R']])}
    <small>ATR 为平均真实波幅，R 为开仓时的止损距离。</small>
    </section>
    <section class="panel block"><h2>策略流程图</h2>${strategyFlow(s)}</section>`
}
let accountTab='current'
let priceBasis='mark'

function positionValues(p, leverage, quote){
  const size=Math.abs(p.qty)
  const useMark=priceBasis==='mark' && quote.mark!=null
  const price=useMark?quote.mark:quote.close
  const pnl=p.qty*(price-p.entry)
  const margin=size*p.entry*(1/leverage+live.feeRate)
  // Solve cash + qty * (price - entry) = maintenanceRate * size * price.
  const liquidation=(p.qty*p.entry-p.cash)/(p.qty-size*live.maintenanceRate)
  return {size,price,useMark,pnl,margin,roe:pnl/margin,value:size*price,liquidation}
}

function openPosition(s,p,quote){
  if(!p.qty)return `<div class="no-position">${icon('model',26)}暂无持仓</div>`
  if(!quote)return '<div class="no-position">仓位行情待更新</div>'
  const leverage=s.params.leverage
  const v=positionValues(p,leverage,quote)
  const fields=[
    ['symbol','合约',`<div class="pair"><span class="side ${p.qty>0?'long':'short'}">${p.qty>0?'多':'空'}</span>${p.position}USDT</div>
      <div class="badges"><span>永续</span><span>模拟全仓</span><span>${leverage}×</span></div>`],
    ['size','持仓量 ('+p.position+')',num(v.size,p.position==='BTC'?4:2)],
    ['value','仓位价值',num(v.value)],
    ['entry','开仓均价',num(p.entry)],
    ['price',v.useMark?'标记价格':'收盘价',num(v.price)],
    ['liq','预估强平价',v.liquidation>0?num(v.liquidation):'—'],
    ['margin','预估保证金',num(v.margin)],
    ['pnl','未实现盈亏 (收益率)',`<strong class="${signClass(v.pnl)}">${signed(v.pnl)+num(v.pnl)}<span>(${val('gain',v.roe)})</span></strong>`],
    ['exits','止盈 / 止损',`<span class="gain">${num(p.target)}</span><span class="loss">${num(p.stop)}</span>`]
  ]
  return `<dl class="position-grid">${fields.map(([k,label,value])=>
    `<div class="pos-${k}"><dt>${label}</dt><dd>${value}</dd></div>`).join('')}</dl>
    <div class="pos-foot"><span>${icon('clock',14)}开仓于 ${beijing(p.opened)} 北京时间</span>
    <span>${quote.mark==null?'标记价格暂缺，按 1 分钟收盘价估值':'按 1 分钟'+(v.useMark?'标记价格':'收盘价')+'估值'} · 金额单位 USDT</span></div>`
}

const exitReasons={stop:'止损',target:'止盈',timeout_or_flip:'到期或反向',end:'回测结束',liquidation:'强平'}

function orderRecords(p){
  const records=[]
  function entry(time,asset,qty,price){
    records.push({time,asset,qty,price,action:qty>0?'买入开多':'卖出开空',reason:'信号入场'})
  }
  for(const t of p.trades){
    entry(t.start,t.asset,t.qty,t.entry)
    records.push({time:t.end,asset:t.asset,qty:-t.qty,price:t.price,
      action:t.qty>0?'卖出平多':'买入平空',reason:exitReasons[t.reason]||'退出'})
  }
  if(p.qty)entry(p.opened,p.position,p.qty,p.entry)
  return records.reverse()
}

function orderTable(orders){
  if(!orders.length)return '<div class="no-position">暂无订单记录</div>'
  const columns=['成交时间（北京时间）','合约','操作','成交数量（币）','成交均价','成交额（USDT）','成交原因']
  const rows=orders.map(o=>{
    const amount=Math.abs(o.qty)
    const cells=[beijing(o.time),o.asset+'USDT',o.action,num(amount,o.asset==='BTC'?4:2),
      o.price?num(o.price,4):'—',o.price?num(amount*o.price):'—',o.reason]
    return `<tr>${cells.map((value,i)=>`<td data-label="${columns[i]}" class="${i===2?signClass(o.qty):''}">${value}</td>`).join('')}</tr>`
  }).join('')
  return `<div class="tablewrap"><table class="transactions orders" aria-label="模拟订单记录">
    <thead><tr>${columns.map(c=>'<th>'+c+'</th>').join('')}</tr></thead><tbody>${rows}</tbody></table></div>`
}

function accountPanel(s,m){
  const orders=orderRecords(live.items[s.id])

  const p=live.items[s.id], quote=live.quotes?.[p.position]
  const stats=[['账户权益',p.series.at(-1)],['账户余额',p.cash],['初始资金',p.series[0]],['累计手续费',p.fees],['净支付资金费',p.funding]]
  const selector=accountTab==='current' && p.qty && quote?.mark!=null?`<select aria-label="仓位估值价格" id="price-basis">
    <option value="mark" ${priceBasis==='mark'?'selected':''}>标记价格</option>
    <option value="close" ${priceBasis==='close'?'selected':''}>收盘价</option></select>`:''
  return `<section class="panel account">
    <div class="account-head"><h2>模拟账户 <small>USDT</small></h2>
    <button data-action="position-help">${icon('help',15)}仓位说明</button></div>
    <dl class="balances">${stats.map(([label,value])=>`<div><dt>${label}</dt><dd>${value==null?'—':num(value)}</dd></div>`).join('')}</dl>
    <div class="position-tools"><div class="position-tabs">
      <button data-action="current" aria-pressed="${accountTab==='current'}">当前仓位 (${p.qty?1:0})</button>
      <button data-action="closed" aria-pressed="${accountTab==='closed'}">历史仓位 (${m.count})</button>
      <button data-action="orders" aria-pressed="${accountTab==='orders'}">订单记录 (${orders.length})</button>
    </div>${accountTab==='closed'?exportTrades(m):selector}</div>
    ${accountTab==='orders'?orderTable(orders):accountTab==='closed'?tradeTable(m):openPosition(s,p,quote)}
    </section>`
}

function positionHelp(){
  modal('仓位说明',`<dl>
    <dt>模拟全仓与杠杆</dt><dd>一个账户只持有一个合约，全部余额参与风险计算。合约旁显示策略的杠杆上限，实际仓位由风险预算决定。</dd>
    <dt>标记价格与收盘价</dt><dd>两种价格均取 Gate 最近一根已收盘的 1 分钟线。切换价格会重算仓位价值、未实现盈亏和仓位收益率。账户权益与收益曲线始终按成交收盘价计算。</dd>
    <dt>未实现盈亏与收益率</dt><dd>未实现盈亏等于带方向的持仓量乘以估值价格与开仓均价之差。仓位收益率等于未实现盈亏除以预估保证金。手续费和资金费已计入账户余额。</dd>
    <dt>预估保证金与强平价</dt><dd>预估保证金按开仓价值除以策略杠杆上限，再加按开仓价值估算的平仓手续费。预估强平价为模拟权益降至仓位价值 ${percent(live.maintenanceRate)} 时对应的价格，无正数解时显示“—”。两项均为模拟估算，不代表交易所实际清算结果。</dd>
  </dl>`)
}

function exportTrades(m){
  return m.count?'<button class="control" data-action="trades" aria-label="导出 CSV">'+icon('download',16)+'<span>导出 CSV</span></button>':''
}

function tradeTable(m){
  const formatTime=section==='paper'?beijing:stamp
  const zone=section==='paper'?'北京时间':'UTC'
  return m.count?`<div class="tablewrap"><table class="transactions"><thead><tr>${[`开仓时间 (${zone})`,`平仓时间 (${zone})`,'合约','方向','数量','开仓价','平仓价','退出原因','净盈亏 (USDT)'].map(t=>'<th>'+t+'</th>').join('')}</tr></thead>
    <tbody>${[...m.trades].reverse().map(t=>`<tr><td>${formatTime(t.start)}</td><td>${formatTime(t.end)}</td><td>${t.asset}</td><td class="${signClass(t.qty)}">${t.qty>0?'多':'空'}</td><td>${Math.abs(t.qty)}</td><td>${num(t.entry)}</td><td>${num(t.price)}</td><td>${exitReasons[t.reason]}</td><td class="${signClass(t.pnl)}">${signed(t.pnl)+num(t.pnl)}</td></tr>`).join('')}</tbody></table></div>`:
    '<div class="empty">所选区间内暂无平仓记录</div>'
}

function performance(s,paper){
  const m=metrics(s,paper)
  chartData=m
  const p=live.items[s.id]
  const summary=Object.entries(measures).filter(([k])=>!paper||k!=='sharpe').map(([k,name])=>[name,val(k,m[k]),cls(k,m[k])])
  if(paper)summary.splice(2,0,['累计盈亏',signed(m.gain)+num(p.series.at(-1)-p.series[0])+' USDT',signClass(m.gain)])
  return `<div class="subheader"><div><h2>${paper?'实时模拟':'历史回测'}</h2><small>${paper?`行情区间 ${beijing(m.start)} — ${beijing(m.end)} 北京时间`:`${stamp(m.start)} — ${stamp(m.end)} UTC`}</small></div>
    ${paper?'<div class="flex">'+liveTime()+'</div>':periodControl()}</div>
    ${paper?accountPanel(s,m):''}
    <section class="panel block performance">${tiles(summary)}
    <h3>累计收益率</h3><div class="plot"><svg role="img" aria-label="区间累计收益率折线图"></svg><div class="tip"></div></div>
    <small>${paper?'每分钟按已收盘行情模拟，计入浮动盈亏和盘中回撤。信号仍按小时线计算。每 5 分钟发布一次，页面每分钟检查更新。':
    '区间收益按期初权益计算，回撤按小时收盘权益计算。全期盘中最大回撤为 '+percent(s.intraday)+'。'}</small>
    </section>
    ${paper?'':`<section class="panel ledger"><div class="subheader"><h2>平仓记录 <small>${m.count} 笔</small></h2>
      ${exportTrades(m)}</div>${tradeTable(m)}</section>`}
    <p class="note">交易时间取成交所在${paper?'模拟周期':'小时'}的起始时刻。单边手续费 0.075%，单边滑点 0.02%，计入历史资金费。胜率按区间内平仓的完整交易计算。</p>`
}
function drawChart(){
  const plot=$('.plot')
  if(!plot)return
  const svg=plot.querySelector('svg'),tip=plot.querySelector('.tip')
  const {series,times,start,end,gain}=chartData
  const a=series.map(v=>v/series[0]-1)
  const w=plot.clientWidth,h=plot.clientHeight,l=w<520?52:68,r=w-19,b=h-32
  const lo=Math.min(0,...a),hi=Math.max(0,...a)
  const pad=(hi-lo||.1)*.08,min=lo-pad,max=hi+pad
  const x=i=>l+(r-l)*(times[i]-start)/(end-start),y=v=>b-(v-min)/(max-min)*(b-10)
  const points=a.map((v,i)=>x(i).toFixed(1)+','+y(v).toFixed(1)).join(' ')
  const ticks=w<285?2:w<520?3:w<780?5:7
  const nearest=t=>{
    let left=0,right=times.length-1
    while(left<right){
      const mid=Math.floor((left+right)/2)
      if(times[mid]<t)left=mid+1
      else right=mid
    }
    return left && t-times[left-1]<times[left]-t ? left-1 : left
  }
  plot.style.color=gain<0?'var(--red)':'var(--green)'
  svg.innerHTML=`<defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".26"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    ${Array.from({length:5},(_,i)=>{
      const v=lo+(hi-lo||max)*i/4
      return `<path d="M${l} ${y(v)}H${r}" stroke="var(--border)" stroke-dasharray="4 4"/><text x="${l-10}" y="${y(v)+4}" text-anchor="end">${num(v*100,hi-lo<.1?2:1)}%</text>`
    }).join('')}
    ${Array.from({length:ticks},(_,i)=>{
      const idx=nearest(start+i*(end-start)/(ticks-1))
      return `<text x="${x(idx)}" y="${h-6}" text-anchor="${i===0?'start':i===ticks-1?'end':'middle'}">${section==='paper'?beijing(times[idx]).slice(5,10):date(times[idx])}</text>`
    }).join('')}
    <polygon fill="url(#area)" points="${l},${b} ${points} ${r},${b}"/>
    <polyline points="${points}" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="2"/>
    <g visibility="hidden"><path stroke="var(--muted)" stroke-dasharray="3 3" d="M0 10V${b}"/><circle r="4.5" fill="currentColor" stroke="var(--text)" stroke-width="1.5"/></g>`
  plot.onpointermove=e=>{
    const px=e.clientX-plot.getBoundingClientRect().left
    const i=nearest(start+(px-l)/(r-l)*(end-start))
    const g=svg.querySelector('g')
    g.setAttribute('visibility','visible')
    g.setAttribute('transform','translate('+x(i)+' 0)')
    g.querySelector('circle').setAttribute('cy',y(a[i]))
    tip.innerHTML=(section==='paper'?beijing(times[i])+' 北京时间':stamp(times[i])+' UTC')+'<br>收益率 '+val('gain',a[i])+'<br>权益 '+num(series[i])+(selected===spxStrategy?' USD':' USDT')
    tip.style.display='block'
    tip.style.left=Math.max(0,x(i)+(x(i)>w-tip.offsetWidth-20?-tip.offsetWidth-10:10))+'px'
  }
  plot.onpointerleave=()=>{svg.querySelector('g').setAttribute('visibility','hidden');tip.style.display='none'}
}
window.addEventListener('resize',()=>{if(chartData)drawChart()})

function modal(title,body){
  dialog.innerHTML=`<div class="subheader"><h2>${title}</h2><button class="square" data-action="close" aria-label="关闭">${icon('close',22)}</button></div>${body}`
  dialog.showModal()
}
function filter(){
  const options=(values,key,label)=>values.map(v=>`<option value="${v}" ${v===state[key]?'selected':''}>${v?label(v):'不限'}</option>`).join('')
  modal('筛选策略',`<form><label>决策周期<select name="cadence">${options([0,1,4,8,12,24],'cadence',v=>v+' 小时')}</select></label>
    <label>最大回撤幅度<select name="limit">${options([0,5,10,15,20,30,40,50],'limit',v=>'不超过 '+v+'%')}</select></label>
    <div class="flex"><button type="button" class="control" data-action="clear">重置</button><button class="control primary">应用筛选</button></div></form>`)
  dialog.querySelector('form').onsubmit=e=>{
    e.preventDefault()
    const form=new FormData(e.target)
    state.cadence=+form.get('cadence')
    state.limit=+form.get('limit')
    dialog.close()
    updateList()
  }
}
function help(){
  modal('指标说明',`<dl>
    <dt>美股期权</dt><dd>SPXW V6 以 1,000 USD 起算。历史榜仅展示 2026 年模型估价，夏普比率按 252 个交易日年化。12 月 15–18 日为估价补录，后续按富途组合报价模拟。加密货币与美股的行情频率、样本期不同。</dd><dt>加密货币数据范围</dt><dd>Gate BTC、ETH USDT 永续合约。历史回测覆盖 2025-01-01 至 ${date(strategies.end-DAY)}，近 N 天从回测末日向前计算。实时模拟详情使用北京时间，历史回测和导出文件使用 UTC。</dd>
    <dt>收益率与回撤</dt><dd>收益率为区间权益变化除以期初权益，含浮动盈亏。最大回撤取此前峰值到后续低点的最大跌幅。回测榜按小时收盘权益计算，模拟榜含小时内高低价估算。回测曲线每 6 小时采样一次，模拟曲线在切换后保留最近 7 天的 1 分钟数据，更早的记录按小时展示。</dd>
    <dt>夏普比率</dt><dd>日收益率均值除以样本标准差，再乘以 √365，无风险利率按 0 计算。无波动时显示“—”。</dd>
    <dt>胜率与交易次数</dt><dd>区间内净盈利的平仓笔数占全部平仓笔数的比例。没有平仓时胜率显示“—”。</dd>
    <dt>实盘模拟</dt><dd>加密货币策略从 ${stamp(live.start)} UTC 以 1,000 USDT 空仓起算，自 ${stamp(live.switch||live.start)} UTC 起按 1 分钟收盘行情回放。每个决策时点仅在对应小时的第一根 1 分钟线上判断入场，逐小时更新跟踪止损。页面显示最近发布的快照，不涉及实际下单。</dd>
    <dt>研究说明</dt><dd>策略中文名用于展示，原始试验编号保留在详情页。回测区间曾多次用于参数筛选，历史表现可能高估未来收益。</dd></dl>`)
}
function download(rows,name){
  const csv=rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')
  const link=document.createElement('a')
  link.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}))
  link.download=name+'.csv'
  link.click()
  setTimeout(()=>URL.revokeObjectURL(link.href),1000)
}
function exportList(){
  const list=filtered()
  if(!list.length)return notify('没有可导出的策略')
  const keys=Object.keys(measures).filter(k=>page!=='paper'||k!=='sharpe')
  download([['排名','策略名称','策略编号','市场','周期(h)','开始 UTC','结束 UTC',...keys.map(k=>measures[k])],
    ...list.map((m,i)=>[i+1,m.s.name,m.s.id,markets[m.s.market],m.s.params.cadence,stamp(m.start),stamp(m.end),
      ...keys.map(k=>val(k,m[k]).replaceAll(',','').replace(/^\+/,''))])],pages[page][1]+'-'+date(list[0].end))
}
let pending=false
async function fetchSnapshot(){
  const controller=new AbortController()
  const timeout=setTimeout(()=>controller.abort(),10000)
  try{
    const response=await fetch('./simulation.js?v='+Date.now(),
      {cache:'no-store',signal:controller.signal})
    if(!response.ok)throw Error('snapshot unavailable')
    const source=(await response.text()).trim()
    const prefix='window.simulation='
    if(!source.startsWith(prefix)||!source.endsWith(';'))throw Error('invalid snapshot format')
    const next=JSON.parse(source.slice(prefix.length,-1))
    if(next.interval!==60 || next.start!==live.start || !Number.isFinite(next.updatedAt) ||
       !Number.isFinite(next.end) || !Array.isArray(next.times) || next.times.at(-1)!==next.end ||
       !strategies.items.every(s=>next.items?.[s.id]?.series?.length===next.times.length &&
          Array.isArray(next.items[s.id].trades)) || !next.quotes?.BTC || !next.quotes?.ETH)
      throw Error('invalid snapshot')
    return next
  }finally{clearTimeout(timeout)}
}
async function refresh(manual){
  if(pending || location.protocol==='file:'){
    if(manual && location.protocol==='file:')notify('离线预览使用内置快照')
    return
  }
  pending=true
  try{
    const [gate,us]=await Promise.allSettled([fetchSnapshot(),refreshSpx()])
    if(us.value&&(section==='paper'||(!selected&&page==='paper')))render()
    if(selected===spxStrategy){
      if(section==='paper'&&!us.value&&$('.subheader .flex'))$('.subheader .flex').outerHTML=spxHeartbeat()
      if(manual)notify(us.status==='rejected'?'美股更新失败，保留当前快照':us.value?'美股模拟已更新':'美股已是最新快照')
      return
    }
    if(gate.status==='rejected')throw gate.reason
    const next=gate.value
    const expected=Math.floor((Date.now()/1000-90)/300)*300
    if(next.end>live.end || (next.end===live.end && next.updatedAt>(live.updatedAt||0))){
      live=window.simulation=next
      if(section==='paper'||(!selected&&page==='paper'))render()
      if(manual)notify('模拟数据已更新')
    }else if(manual)notify(live.end<expected?'暂未获取到更新的行情':'已是最新发布的快照')
  }catch{
    if(manual)notify('更新失败，保留当前快照')
  }finally{
    pending=false
    if(selected!==spxStrategy && $('.dot') && !$('.dot.stale') && Date.now()/1000-live.end>600)render()
  }
}
function checkSnapshot(){
  if(!document.hidden&&(section==='paper'||(!selected&&page==='paper')))refresh(false)
}
setInterval(checkSnapshot,60000)
document.addEventListener('visibilitychange',checkSnapshot)
function render(){
  const [,tab,id,part]=location.hash.split('/')
  page=Object.hasOwn(pages,tab)?tab:'rank'
  state=states[page]
  selected=page===tab?items.find(s=>s.id===id):null
  if((tab && page!==tab)||(id && !selected))history.replaceState(null,'','#/'+page)
  section=selected?(Object.hasOwn(sections,part)?part:'overview'):null
  chartData=null
  document.title=(selected?selected.name:page==='rank'?'策略排行榜':pages[page][1])+' · StrategyQuant'
  $('nav').innerHTML=Object.entries(pages).map(([k,[glyph,label]])=>`<a href="#/${k}" ${page===k?'aria-current="page"':''}>${icon(glyph)}${label}</a>`).join('')
  if(selected)detail()
  else leaderboard()
}
document.addEventListener('click',e=>{
  const button=e.target.closest('[data-action]')
  if(!button){
    if(e.target===dialog)dialog.close()
    const spxRow=e.target.closest('[data-spx-date]')
    if(spxRow)return spxAction('spx-row',spxRow.dataset.spxDate)
    if(!e.target.closest('a,button')){
      const row=e.target.closest('[data-href]')
      if(row)location.hash=row.dataset.href
    }
    return
  }
  const {action,key,market}=button.dataset
  if(action.startsWith('spx-'))return spxAction(action,key)
  switch(action){
    case 'position-help':return positionHelp()
    case 'orders':
    case 'closed':
    case 'current':
      accountTab=action
      $('.account').outerHTML=accountPanel(selected,chartData)
      return
    case 'help':return help()
    case 'close':return dialog.close()
    case 'refresh':return refresh(true)
    case 'filter':return filter()
    case 'clear':return dialog.querySelectorAll('select').forEach(s=>s.value='0')
    case 'export':return exportList()
    case 'trades':
      if(selected===spxStrategy)return download([spxColumns,...chartData.trades.map(spxFields)],selected.id+'-'+section)
      return download([['开仓 UTC','平仓 UTC','资产','带方向数量','开仓价','平仓价','原因','净盈亏 USDT'],
      ...chartData.trades.map(t=>[stamp(t.start),stamp(t.end),t.asset,t.qty,t.entry,t.price,t.reason,t.pnl])],selected.id+'-'+section)
    case 'reset':Object.assign(state,newState());return leaderboard()
    case 'period':
      days=Number(button.dataset.days)
      return render()
    case 'market':state.market=market;break
    case 'sort':
      state.direction=state.sort===key?-state.direction:key==='dd'?1:-1
      state.sort=key
      break
  }
  updateList()
})
document.addEventListener('change',e=>{
  if(e.target.id==='price-basis'){
    priceBasis=e.target.value
    $('.account').outerHTML=accountPanel(selected,chartData)
    $('#price-basis').focus({preventScroll:true})
  }
})
document.addEventListener('input',e=>{
  if(e.target.type==='search'){state.q=e.target.value;updateList()}
})
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!selected&&!dialog.open&&!e.ctrlKey&&!e.metaKey&&e.target.tagName!=='INPUT'){
    e.preventDefault();$('input[type=search]').focus()
  }
})
window.addEventListener('hashchange',()=>{accountTab='current';dialog.close();render();checkSnapshot();window.scrollTo(0,0)})
render()
checkSnapshot()
