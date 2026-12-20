const $ = selector => document.querySelector(selector)
const main = $('main')
const dialog = $('#dialog')
const DAY = 86400
const types = {all:'全部策略', trend:'趋势跟踪', pullback:'回调交易', breakout:'通道突破', model:'模型预测'}
const periods = {30:'近 30 天',90:'近 90 天',180:'近 180 天',365:'近 1 年',0:'全部'}
const measures = {gain:'收益率', dd:'最大回撤', sharpe:'夏普比率', win:'胜率', count:'交易次数'}
const sections = {overview:['diagram','策略概览'], history:['chart','历史回测'], paper:['pulse','实时模拟']}
const pages = {rank:['trophy','策略排行'], paper:['pulse','模拟跟踪'], stars:['star','我的收藏']}
const items = strategies.items
let live = window.simulation
let page, selected, section, chartData
let days = 90
let state
const newState = () => ({type:'all', q:'', sort:'gain', direction:-1, limit:0, cadence:0, index:0})
const states = Object.fromEntries(Object.keys(pages).map(k=>[k,newState()]))
const storage = {
  read(k, fallback){try{return JSON.parse(localStorage.getItem('sq-'+k)) ?? fallback}catch{return fallback}},
  write(k,v){try{localStorage.setItem('sq-'+k,JSON.stringify(v))}catch{notify('浏览器未允许保存设置')}}
}
const stars = new Set(storage.read('stars',[]))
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
  const source = paper?live.items[s.id]:s
  const series = paper||!days?source.series:s.series.slice(-days*4-1)
  const end = paper?live.end:strategies.end
  const step = paper?3600:21600
  const start = end-(series.length-1)*step
  const trades = source.trades.filter(t=>t.end>=start)
  const daily = series.filter((_,i)=>i%(DAY/step)===0)
  const returns = daily.slice(1).map((v,i)=>v/daily[i]-1)
  const mean = returns.reduce((a,b)=>a+b,0)/returns.length
  const std = Math.sqrt(returns.reduce((a,v)=>a+(v-mean)**2,0)/(returns.length-1))
  const count = trades.length
  return {s,series,start,end,step,trades,count, gain:series.at(-1)/series[0]-1,
    dd:paper?source.drawdown:s.drawdowns[days], sharpe:std?mean/std*Math.sqrt(365):null,
    win:count?trades.filter(t=>t.pnl>0).length/count:null}
}
function filtered(){
  const {type,q,cadence,limit,sort,direction}=state
  return items.filter(s=>(page!=='stars'||stars.has(s.id))&&(type==='all'||s.category===type)
      &&(!cadence||s.params.cadence===cadence)
      &&(s.name+' '+s.id+' '+types[s.category]+' '+s.params.cadence+'h').includes(q.trim().toLowerCase()))
    .map(s=>metrics(s,page==='paper')).filter(m=>!limit||m.dd<=limit/100)
    .sort((a,b)=>a[sort]==null?Number(b[sort]!=null):b[sort]==null?-1:
      (a[sort]-b[sort])*direction || b.gain-a.gain)
}
function spark(m,large=false){
  const w=large?200:120,h=large?60:34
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
  const d=points.map(i=>(w*i/(a.length-1)).toFixed(1)+','+(diff?h-5-(h-10)*(a[i]-min)/diff:h/2).toFixed(1)).join(' ')
  const id='curve-'+m.s.id+(large?'-top':'')
  return `<svg aria-hidden="true" class="spark ${signClass(m.gain)}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">
    <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".27"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <polygon points="0,${h} ${d} ${w},${h}" fill="url(#${id})"/>
    <polyline points="${d}" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="${large?1.9:1.55}" vector-effect="non-scaling-stroke"/></svg>`
}
function avatar(s){
  const specials={'robust-targets':['bolt','orange'], 'drawdown-min':['shield','cyan'],
    'drawdown-caps':['breakout','pink'],'drawdown-refined':['target','purple'],
    'drawdown20':['shield','blue'],'forecast-risk':['pulse','orange'],'target-5000-dd40':['model','blue']}
  const [glyph,color] = specials[s.id] || [s.category, {model:'purple',trend:'blue',pullback:'purple',breakout:'cyan'}[s.category]]
  return `<span class="avatar ${color}">${icon(glyph,22)}</span>`
}
function favorite(s,wide=false){
  const active=stars.has(s.id), label=active?'取消收藏':'收藏'
  return `<button data-action="favorite" data-id="${s.id}" title="${label}" aria-label="${label}${s.name}" aria-pressed="${active}" class="star ${wide?'control':'square'}">${icon('star')}${wide?(active?'已收藏':'收藏'):''}</button>`
}
function target(s){
  return '#/'+page+'/'+s.id+'/'+(page==='paper'?'paper':'overview')
}
function podium(list){
  return list.slice(0,3).map((m,i)=>{
    const s=m.s, key=state.sort
    return `<a class="podium place${i+1}" href="${target(s)}">
      <div class="rays"></div>${medal(i+1)}
      <div class="identity">${avatar(s)}<div><strong>${s.name}</strong><small>${types[s.category]}<b>·</b>${s.params.cadence}H</small></div></div>
      <div class="highlight"><span>${measures[key]}</span><strong class="${cls(key,m[key])}">${val(key,m[key])}</strong></div>
      ${spark(m,true)}
    </a>`
  }).join('')
}
function periodControl(){
  return `<div class="periods" aria-label="回测区间">${[30,90,180,365,0].map(d=>`<button data-action="period" data-days="${d}" aria-pressed="${d===days}">${periods[d]}</button>`).join('')}</div>`
}
function liveTime(){
  const stale = Date.now()/1000-live.end>7200
  return `<span class="time"><i class="dot ${stale?'stale':''}"></i>${stale?'模拟快照':'模拟更新'}于 ${stamp(live.end)} UTC</span><button class="square" data-action="refresh" aria-label="检查更新" title="检查更新">${icon('refresh',16)}</button>`
}
function leaderboard(){
  const paper=page==='paper'
  main.innerHTML=`<div class="titlebar">
    <div class="title"><h1>${{rank:'策略排行榜',stars:'我的收藏',paper:'模拟跟踪'}[page]}</h1>
    ${paper?liveTime():'<span class="time">'+icon('clock',15)+'回测截至 '+date(strategies.end-DAY)+'</span>'}</div>
    ${paper?'<span class="time">起始资金 1,000 USDT · 每小时模拟</span>':periodControl()}
    </div>
    <div class="podiums"></div>
    <section class="panel ranking">
      <div class="toolbar">
        <div class="types">${Object.entries(types).map(([k,label])=>`<button data-action="type" data-kind="${k}">${label}${k==='all'?'<small></small>':''}</button>`).join('')}</div>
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
  const size=10, pages=Math.ceil(list.length/size)
  state.index=Math.max(0,Math.min(pages-1,state.index))
  document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.kind===state.type))
  $('.types small').textContent=page==='stars'?stars.size:items.length
  $('[data-action=filter]').classList.toggle('applied',!!(state.limit||state.cadence))
  $('.podiums').innerHTML=page==='rank'?podium(list):''
  const unstarred=page==='stars'&&!stars.size
  if(!list.length){
    $('#results').innerHTML=`<div class="empty">${icon(unstarred?'star':'search',30)}<h3>${unstarred?'还没有收藏策略':'没有匹配的策略'}</h3>${unstarred?'<a class="control" href="#/rank">查看排行榜</a>':'<button class="control" data-action="reset">清空筛选</button>'}</div>`
    return
  }
  const columns=Object.keys(measures).filter(k=>!paper||k!=='sharpe')
  const heads = columns.map(k=>{
    const dir=state.sort===k?(state.direction===1?'up':'down'):'sort'
    return `<th class="metric-${k}" aria-sort="${dir==='up'?'ascending':dir==='down'?'descending':'none'}"><button data-action="sort" data-key="${k}">${measures[k]}${icon(dir,14)}</button></th>`
  }).join('')
  const rows=list.slice(size*state.index,size*(state.index+1)).map((m,i)=>{
    const s=m.s, n=i+1+state.index*size
    const p=live.items[s.id]
    return `<tr data-href="${target(s)}"><td>${n<=3?`<span class="rank place${n}">${n}</span>`:n}</td>
      <td><a class="identity" href="${target(s)}">${avatar(s)}<div><strong>${s.name}</strong><small>BTC / ETH<b>·</b>${s.params.cadence}H</small></div></a></td>
      <td class="category"><span class="tag ${s.category}">${types[s.category]}</span></td>
      ${paper?`<td class="position">${p.qty?p.position+(p.qty>0?' 多':' 空'):'空仓'}</td>`:''}
      ${columns.map(k=>`<td class="metric-${k} ${cls(k,m[k])}">${val(k,m[k])}</td>`).join('')}
      <td class="curve">${spark(m)}</td><td>${favorite(s)}</td></tr>`
  }).join('')
  const pager = pages<2?'':`<div class="pager"><button aria-label="上一页" data-action="page" data-i="${state.index-1}" ${!state.index?'disabled':''}>${icon('prev',16)}</button>
    ${Array.from({length:pages},(_,i)=>`<button data-action="page" data-i="${i}" aria-pressed="${state.index===i}">${i+1}</button>`).join('')}
    <button aria-label="下一页" data-action="page" data-i="${state.index+1}" ${state.index===pages-1?'disabled':''}>${icon('next',16)}</button></div>`
  $('#results').innerHTML=`<div class="tablewrap"><table class="board"><thead><tr><th>排名</th><th>策略名称</th><th class="category">策略类型</th>${paper?'<th class="position">持仓</th>':''}${heads}<th class="curve">收益走势</th><th>收藏</th></tr></thead>
    <tbody>${rows}</tbody></table></div>
    <div class="bottom"><span>共 ${list.length} 个策略</span>${pager}</div>`
}

function detail(){
  const s=selected
  main.innerHTML=`<a class="breadcrumb" href="#/${page}">${icon('back',16)} 返回${page==='rank'?'策略排行榜':pages[page][1]}</a>
    <div class="detailtitle"><div class="identity">${avatar(s)}<div><h1>${s.name}</h1>
    <small>${types[s.category]}<b>·</b>BTC / ETH 永续<b>·</b>${s.params.cadence}H<b>·</b>${s.id}</small></div></div>${favorite(s,true)}</div>
    <div class="tabs">${Object.entries(sections).map(([k,[glyph,label]])=>`<a href="#/${page}/${s.id}/${k}" ${section===k?'aria-current="page"':''}>${icon(glyph)}${label}</a>`).join('')}</div>
    ${section==='overview'?overview(s):performance(s,section==='paper')}`
  if(chartData) drawChart()
}
function tiles(pairs){
  return `<div class="tiles">${pairs.map(([title,value,c=''])=>`<div><span>${title}</span><strong class="${c}">${value}</strong></div>`).join('')}</div>`
}
function overview(s){
  const p=s.params, weight=Math.round(100*p.blend)
  const factors={trend:'动量',breakout:'通道位置',pullback:'动量与 6 小时回调'}
  const model=s.model==='组合模型'?'岭回归和方向分类器组成的模型':s.model+'模型'
  const input=weight===100?`直接采用${model}对未来 ${p.horizon} 小时的预测分数`:
    `将${model}对未来 ${p.horizon} 小时的预测分数与 ${s.window} 小时${factors[p.style]}信号加权，模型权重为 ${weight}%`
  const extra=p.bucket_size?`同方向上一笔亏损时，下一次该方向开仓量缩至原来的 ${p.bucket_size*100}%。`:''
  const steps=[['data','读取行情','BTC / ETH 小时线'],['pulse','信号评分',s.model+' · '+p.horizon+'H'],
    ['target','判断入场','绝对分数 > '+p.threshold],['shield','控制仓位','风险预算 '+Number((p.risk*100).toFixed(3))+'%'],['chart','平仓结算','止盈、止损或信号退出']]
  return `<section class="panel block"><h2>策略描述</h2>
    <p>每 ${p.cadence} 小时评估一次 BTC 和 ETH 的 USDT 永续合约。${input}。空仓时选择绝对分数更高的合约，分数超过 ${p.threshold} 做多，低于 −${p.threshold} 做空，否则等待下次评估。</p>
    <p>初始止损距离为 ${p.stop_atr} 倍 ATR，限制在入场价的 0.3% 至 20% 之间。仓位受单笔风险预算和杠杆上限约束，账户回撤时按比例缩仓。${extra}${p.eth_short_size?'ETH 空单再乘以 '+p.eth_short_size+'。':''}${p.trail?'每小时以 '+p.trail+' 倍 ATR 更新跟踪止损。':''}价格触及保护价、持仓到期或决策时出现反向强信号时平仓。</p>
    ${tiles([['决策周期',p.cadence+' 小时'],['杠杆上限',p.leverage+'×'],['最长持仓',p.duration+' 小时'],['多单止盈',p.reward+'R'],['空单止盈',(p.short_reward||p.reward)+'R']])}
    <small>ATR 为平均真实波幅，R 为开仓时的止损距离。</small>
    </section>
    <section class="panel block"><h2>策略流程图</h2><div class="flow">${steps.map(([glyph,title,desc])=>`<div>${icon(glyph,24)}<strong>${title}</strong><small>${desc}</small></div>`).join(icon('arrow',22))}</div></section>
    <div class="links">${['history','paper'].map(k=>`<a class="panel" href="#/${page}/${s.id}/${k}">${icon(sections[k][0])}查看${sections[k][1]}${icon('arrow')}</a>`).join('')}</div>`
}
let positionHistory=false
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
    <div class="pos-foot"><span>${icon('clock',14)}开仓于 ${stamp(p.opened)} UTC</span>
    <span>${quote.mark==null?'标记价格暂缺，按小时收盘价估值':'按小时'+(v.useMark?'标记价格':'收盘价')+'估值'} · 金额单位 USDT</span></div>`
}

function accountPanel(s,m){
  const p=live.items[s.id], quote=live.quotes?.[p.position]
  const stats=[['账户权益',p.series.at(-1)],['账户余额',p.cash],['初始资金',p.series[0]],['累计手续费',p.fees],['净支付资金费',p.funding]]
  const selector=p.qty && quote?.mark!=null?`<select aria-label="仓位估值价格" id="price-basis">
    <option value="mark" ${priceBasis==='mark'?'selected':''}>标记价格</option>
    <option value="close" ${priceBasis==='close'?'selected':''}>收盘价</option></select>`:''
  return `<section class="panel account">
    <div class="account-head"><h2>模拟账户 <small>USDT</small></h2>
    <button data-action="position-help">${icon('help',15)}仓位说明</button></div>
    <dl class="balances">${stats.map(([label,value])=>`<div><dt>${label}</dt><dd>${value==null?'—':num(value)}</dd></div>`).join('')}</dl>
    <div class="position-tools"><div class="position-tabs">
      <button data-action="current" aria-pressed="${!positionHistory}">当前仓位 (${p.qty?1:0})</button>
      <button data-action="closed" aria-pressed="${positionHistory}">历史仓位 (${m.count})</button>
    </div>${positionHistory?exportTrades(m):selector}</div>
    ${positionHistory?tradeTable(m):openPosition(s,p,quote)}
    </section>`
}

function positionHelp(){
  modal('仓位说明',`<dl>
    <dt>模拟全仓与杠杆</dt><dd>一个账户只持有一个合约，全部余额参与风险计算。合约旁显示策略的杠杆上限，实际仓位由风险预算决定。</dd>
    <dt>标记价格与收盘价</dt><dd>两种价格均取 Gate 最近一根已收盘小时线。切换价格会重算仓位价值、未实现盈亏和仓位收益率。账户权益与收益曲线始终按成交收盘价计算。</dd>
    <dt>未实现盈亏与收益率</dt><dd>未实现盈亏等于带方向的持仓量乘以估值价格与开仓均价之差。仓位收益率等于未实现盈亏除以预估保证金。手续费和资金费已计入账户余额。</dd>
    <dt>预估保证金与强平价</dt><dd>预估保证金按开仓价值除以策略杠杆上限，再加按开仓价值估算的平仓手续费。预估强平价为模拟权益降至仓位价值 ${percent(live.maintenanceRate)} 时对应的价格，无正数解时显示“—”。两项均为模拟估算，不代表交易所实际清算结果。</dd>
  </dl>`)
}

function exportTrades(m){
  return m.count?'<button class="control" data-action="trades" aria-label="导出 CSV">'+icon('download',16)+'<span>导出 CSV</span></button>':''
}

function tradeTable(m){
  const reasons={stop:'止损',target:'止盈',timeout_or_flip:'到期或反向',end:'回测结束',liquidation:'强平'}
  return m.count?`<div class="tablewrap"><table class="transactions"><thead><tr>${['开仓时间 (UTC)','平仓时间 (UTC)','合约','方向','数量','开仓价','平仓价','退出原因','净盈亏 (USDT)'].map(t=>'<th>'+t+'</th>').join('')}</tr></thead>
    <tbody>${[...m.trades].reverse().map(t=>`<tr><td>${stamp(t.start)}</td><td>${stamp(t.end)}</td><td>${t.asset}</td><td class="${signClass(t.qty)}">${t.qty>0?'多':'空'}</td><td>${Math.abs(t.qty)}</td><td>${num(t.entry)}</td><td>${num(t.price)}</td><td>${reasons[t.reason]}</td><td class="${signClass(t.pnl)}">${signed(t.pnl)+num(t.pnl)}</td></tr>`).join('')}</tbody></table></div>`:
    '<div class="empty">所选区间内暂无平仓记录</div>'
}

function performance(s,paper){
  const m=metrics(s,paper)
  chartData=m
  const p=live.items[s.id]
  const summary=Object.entries(measures).filter(([k])=>!paper||k!=='sharpe').map(([k,name])=>[name,val(k,m[k]),cls(k,m[k])])
  if(paper)summary.splice(2,0,['累计盈亏',signed(m.gain)+num(p.series.at(-1)-p.series[0])+' USDT',signClass(m.gain)])
  return `<div class="subheader"><div><h2>${paper?'实时模拟':'历史回测'}</h2><small>${stamp(m.start)} — ${stamp(m.end)} UTC</small></div>
    ${paper?'<div class="flex">'+liveTime()+'</div>':periodControl()}</div>
    ${paper?accountPanel(s,m):''}
    <section class="panel block performance">${tiles(summary)}
    <h3>累计收益率</h3><div class="plot"><svg role="img" aria-label="区间累计收益率折线图"></svg><div class="tip"></div></div>
    <small>${paper?'按 Gate 已收盘的小时行情独立模拟，包含浮动盈亏。页面每分钟检查已发布的快照，最大回撤含盘中估算。':
    '区间收益按期初权益计算，回撤按小时收盘权益计算。全期盘中最大回撤为 '+percent(s.intraday)+'。'}</small>
    </section>
    ${paper?'':`<section class="panel ledger"><div class="subheader"><h2>平仓记录 <small>${m.count} 笔</small></h2>
      ${exportTrades(m)}</div>${tradeTable(m)}</section>`}
    <p class="note">交易时间取成交所在小时的起始时刻。单边手续费 0.075%，单边滑点 0.02%，计入历史资金费。胜率按区间内平仓的完整交易计算。</p>`
}
function drawChart(){
  const plot=$('.plot')
  if(!plot)return
  const svg=plot.querySelector('svg'),tip=plot.querySelector('.tip')
  const {series,start,step,gain}=chartData
  const a=series.map(v=>v/series[0]-1)
  const w=plot.clientWidth,h=plot.clientHeight,l=w<520?52:68,r=w-19,b=h-32
  const lo=Math.min(0,...a),hi=Math.max(0,...a)
  const pad=(hi-lo||.1)*.08,min=lo-pad,max=hi+pad
  const x=i=>l+(r-l)*i/(a.length-1),y=v=>b-(v-min)/(max-min)*(b-10)
  const points=a.map((v,i)=>x(i).toFixed(1)+','+y(v).toFixed(1)).join(' ')
  const ticks=w<285?2:w<520?3:w<780?5:7
  plot.style.color=gain<0?'var(--red)':'var(--green)'
  svg.innerHTML=`<defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".26"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    ${Array.from({length:5},(_,i)=>{
      const v=lo+(hi-lo||max)*i/4
      return `<path d="M${l} ${y(v)}H${r}" stroke="var(--border)" stroke-dasharray="4 4"/><text x="${l-10}" y="${y(v)+4}" text-anchor="end">${num(v*100,hi-lo<.1?2:1)}%</text>`
    }).join('')}
    ${Array.from({length:ticks},(_,i)=>{
      const idx=Math.round(i*(a.length-1)/(ticks-1))
      return `<text x="${x(idx)}" y="${h-6}" text-anchor="${i===0?'start':i===ticks-1?'end':'middle'}">${date(start+idx*step).slice(step===3600?5:0)}</text>`
    }).join('')}
    <polygon fill="url(#area)" points="${l},${b} ${points} ${r},${b}"/>
    <polyline points="${points}" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="2"/>
    <g visibility="hidden"><path stroke="var(--muted)" stroke-dasharray="3 3" d="M0 10V${b}"/><circle r="4.5" fill="currentColor" stroke="var(--text)" stroke-width="1.5"/></g>`
  plot.onpointermove=e=>{
    const px=e.clientX-plot.getBoundingClientRect().left
    const i=Math.round(Math.min(1,Math.max(0,(px-l)/(r-l)))*(a.length-1))
    const g=svg.querySelector('g')
    g.setAttribute('visibility','visible')
    g.setAttribute('transform','translate('+x(i)+' 0)')
    g.querySelector('circle').setAttribute('cy',y(a[i]))
    tip.innerHTML=stamp(start+i*step)+' UTC<br>收益率 '+val('gain',a[i])+'<br>权益 '+num(series[i])+' USDT'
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
    state.index=0
    dialog.close()
    updateList()
  }
}
function help(){
  modal('指标说明',`<dl>
    <dt>数据范围</dt><dd>Gate BTC、ETH USDT 永续合约。历史回测覆盖 2025-01-01 至 ${date(strategies.end-DAY)}，近 N 天从回测末日向前计算。所有时间均为 UTC。</dd>
    <dt>收益率与回撤</dt><dd>收益率为区间权益变化除以期初权益，含浮动盈亏。最大回撤取此前峰值到后续低点的最大跌幅。回测榜按小时收盘权益计算，模拟榜含小时内高低价估算。回测曲线每 6 小时采样一次，模拟曲线逐小时采样。</dd>
    <dt>夏普比率</dt><dd>日收益率均值除以样本标准差，再乘以 √365，无风险利率按 0 计算。无波动时显示“—”。</dd>
    <dt>胜率与交易次数</dt><dd>区间内净盈利的平仓笔数占全部平仓笔数的比例。没有平仓时胜率显示“—”。</dd>
    <dt>模拟跟踪</dt><dd>每个策略从 ${stamp(live.start)} UTC 以 1,000 USDT 空仓起算，按已收盘的公开小时行情回放。页面显示最近发布的快照，不涉及实际下单。</dd>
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
  download([['排名','策略名称','策略编号','策略类型','周期(h)','开始 UTC','结束 UTC',...keys.map(k=>measures[k])],
    ...list.map((m,i)=>[i+1,m.s.name,m.s.id,types[m.s.category],m.s.params.cadence,stamp(m.start),stamp(m.end),
      ...keys.map(k=>val(k,m[k]).replaceAll(',','').replace(/^\+/,''))])],pages[page][1]+'-'+date(list[0].end))
}
let pending=false
function refresh(manual){
  if(pending)return
  pending=true
  const tag=document.createElement('script')
  tag.src='./simulation.js?v='+Date.now()
  tag.onload=()=>{
    tag.remove()
    pending=false
    if(window.simulation.end>live.end){
      live=window.simulation
      if(section==='paper'||(!selected&&page==='paper'))render()
      notify('模拟数据已更新')
    }else {
      if($('.dot') && !$('.dot.stale') && Date.now()/1000-live.end>7200)render()
      if(manual)notify('已是最新发布的快照')
    }
  }
  tag.onerror=()=>{tag.remove();pending=false;if(manual)notify('更新失败，保留当前快照')}
  document.head.append(tag)
}
setInterval(()=>{if(!document.hidden&&(section==='paper'||(!selected&&page==='paper')))refresh(false)},60000)
function render(){
  const [,tab,id,part]=location.hash.split('/')
  page=Object.hasOwn(pages,tab)?tab:'rank'
  state=states[page]
  selected=items.find(s=>s.id===id)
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
    if(!e.target.closest('a,button')){
      const row=e.target.closest('[data-href]')
      if(row)location.hash=row.dataset.href
    }
    return
  }
  const {action,id,key,kind,i}=button.dataset
  switch(action){
    case 'position-help':return positionHelp()
    case 'closed':
    case 'current':
      positionHistory=action==='closed'
      $('.account').outerHTML=accountPanel(selected,chartData)
      return
    case 'help':return help()
    case 'close':return dialog.close()
    case 'refresh':return refresh(true)
    case 'filter':return filter()
    case 'clear':return dialog.querySelectorAll('select').forEach(s=>s.value='0')
    case 'export':return exportList()
    case 'trades':return download([['开仓 UTC','平仓 UTC','资产','带方向数量','开仓价','平仓价','原因','净盈亏 USDT'],
      ...chartData.trades.map(t=>[stamp(t.start),stamp(t.end),t.asset,t.qty,t.entry,t.price,t.reason,t.pnl])],selected.id+'-'+section)
    case 'reset':Object.assign(state,newState());return leaderboard()
    case 'favorite':
      if(stars.has(id))stars.delete(id)
      else stars.add(id)
      storage.write('stars',[...stars])
      if(page==='stars'&&!selected)return updateList()
      button.outerHTML=favorite(items.find(s=>s.id===id),!!selected)
      return
    case 'period':
      days=Number(button.dataset.days)
      state.index=0
      return render()
    case 'type':state.type=kind;break
    case 'sort':
      state.direction=state.sort===key?-state.direction:key==='dd'?1:-1
      state.sort=key
      break
    case 'page':
      state.index=+i
      updateList()
      return $('.ranking').scrollIntoView({block:'start'})
  }
  state.index=0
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
  if(e.target.type==='search'){state.q=e.target.value; state.index=0;updateList()}
})
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!selected&&!dialog.open&&!e.ctrlKey&&!e.metaKey&&e.target.tagName!=='INPUT'){
    e.preventDefault();$('input[type=search]').focus()
  }
})
window.addEventListener('hashchange',()=>{positionHistory=false;dialog.close();render();window.scrollTo(0,0)})
render()
