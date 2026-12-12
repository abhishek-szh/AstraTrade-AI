import {useEffect,useRef,useState} from 'react';
import type {FormEvent} from 'react';
import {createRoot} from 'react-dom/client';
import {AreaSeries,CandlestickSeries,createChart} from 'lightweight-charts';
import type {UTCTimestamp} from 'lightweight-charts';
import './style.css';

type State = {
  password_required:boolean;
  upstox_account_configured:boolean;
  upstox_oauth_enabled:boolean;
  upstox_oauth_connected:boolean;
  paper_run:{status:'idle'|'running'|'complete'|'failed';processed:number;total:number};
  cash:number; realized:number; unrealized:number; quantity:number; starting_cash:number; fill_count:number;
  halted:boolean; target_long:boolean; instrument:string|null; broker:string; open_orders:unknown[]; mode:'forward'|'replay';
  risk_limits:{exposure_bps:number;daily_loss_bps:number;drawdown_bps:number;orders_per_minute:number};
  decision:{action:string;reason:string;confidence:number|null};
  bars:[string,number,number][]; candles:[string,number,number,number,number,number|null][];
  fills:[string,number,number,number][]; audit:[number,string,string,string][];
  analytics:{net_return:number; max_drawdown:number};
  latency:{samples:number;p50_us:number|null;p95_us:number|null;p99_us:number|null};
};
type Report = {id:string; model:string; created_at:string; brier_score:number; holdout_predictions:number; model_strategy:{net_return:number;max_drawdown:number}};
type Equity = {instrument:string;symbol:string|null;quantity:number};
type BrokerAccount = {available_cash_inr:number|null;holdings:Equity[];positions:Equity[];as_of:string;
  profile:{name:string|null};orders:{symbol:string;quantity:number;side:string;status:string;order_id:string}[]};
type Instrument = {instrument:string;symbol:string|null;name:string|null};
const money = (p:number) => new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'}).format(p/100);
const pct = (n:number) => (n*100).toFixed(2)+'%';
const date = (s:string) => new Date(s).toLocaleString('en-IN',{timeZone:'Asia/Kolkata'});
async function api<T>(path:string, body?:object, method?:string): Promise<T> {
  const res = await fetch('/api/'+path, body === undefined && !method ? undefined : {
    method:method??'POST',headers:{'Content-Type':'application/json','X-Astra-Control':'1'},body:JSON.stringify(body),
  });
  if (!res.ok) {
    const error = await res.json().catch(()=>null);
    throw new Error(res.status===401?'Sign in to continue':typeof error?.detail==='string'?error.detail:res.status===429?'Too many requests. Try again shortly.':'Request failed ('+res.status+')');
  }
  return res.json();
}

function UpstoxAccount({configured,oauth,connected}:{configured:boolean;oauth:boolean;connected:boolean}) {
  const [account,setAccount]=useState<BrokerAccount>();
  const [query,setQuery]=useState('');
  const [matches,setMatches]=useState<Instrument[]>();
  const [accountError,setAccountError]=useState('');
  const [searchError,setSearchError]=useState('');
  const [busy,setBusy]=useState(false);
  const [oauthNotice,setOauthNotice]=useState('');
  const [watchlist,setWatchlist]=useState<Instrument[]>([]);
  const [watchError,setWatchError]=useState('');
  const [selected,setSelected]=useState('');
  const [start,setStart]=useState('');
  const [end,setEnd]=useState('');
  useEffect(()=>{
    if(!configured) return;
    let active=true;
    api<Instrument[]>('upstox/watchlist').then(list=>{if(active)setWatchlist(list);})
      .catch(error=>{if(active)setWatchError(error.message);});
    return ()=>{active=false;};
  },[configured]);
  async function watch(row:Instrument, remove=false){
    setBusy(true);setWatchError('');
    try {
      const result=remove
        ?await api<Instrument[]>('upstox/watchlist?instrument='+encodeURIComponent(row.instrument),undefined,'DELETE')
        :await api<Instrument[]>('upstox/watchlist',{instrument:row.instrument,symbol:row.symbol??row.instrument});
      setWatchlist(result);
      if(remove&&selected===row.instrument)setSelected('');
    } catch(e){setWatchError((e as Error).message);}
    finally{setBusy(false);}
  }
  async function downloadCandles(event:FormEvent){
    event.preventDefault();setBusy(true);setWatchError('');
    try {
      const query=new URLSearchParams({instrument:selected,start,end});
      const response=await fetch('/api/upstox/history?'+query);
      if(!response.ok){
        const error=await response.json().catch(()=>null);
        throw new Error(error?.detail??'Could not retrieve candles.');
      }
      const link=document.createElement('a');
      const url=URL.createObjectURL(await response.blob());
      link.href=url;
      link.download='upstox-candles.csv';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){setWatchError((e as Error).message);}
    finally{setBusy(false);}
  }
  useEffect(()=>{
    const url=new URL(window.location.href);
    const result=url.searchParams.get('upstox');
    if(!result) return;
    const notices:Record<string,string>={connected:'Upstox authorization succeeded. Load your account below.',
      denied:'Upstox authorization was declined.',invalid:'Authorization expired or was invalid. Start again.',
      failed:'Upstox did not exchange the authorization code. Check your app configuration and retry.'};
    setOauthNotice(notices[result]??'Unknown authorization result.');
    url.searchParams.delete('upstox');
    window.history.replaceState(null,'',url);
  },[]);
  async function authorize(){
    setBusy(true);setOauthNotice('');
    try {
      const result=await api<{authorization_url:string}>('upstox/oauth/start',{});
      const url=new URL(result.authorization_url);
      if(url.origin!=='https://api.upstox.com'||url.pathname!=='/v2/login/authorization/dialog') throw new Error('Unexpected authorization address.');
      window.location.assign(url);
    } catch(e){setOauthNotice((e as Error).message);setBusy(false);}
  }
  async function disconnect(){
    setBusy(true);
    try {await api('upstox/oauth/disconnect',{});window.location.reload();}
    catch(e){setOauthNotice((e as Error).message);setBusy(false);}
  }
  async function refresh(){
    setBusy(true);setAccountError('');
    try {setAccount(await api<BrokerAccount>('upstox/account'));}
    catch(e){setAccount(undefined);setAccountError((e as Error).message);}
    finally{setBusy(false);}
  }
  async function search(event:FormEvent){
    event.preventDefault();setBusy(true);setSearchError('');setMatches(undefined);
    try {setMatches(await api<Instrument[]>('upstox/search?q='+encodeURIComponent(query.trim())));}
    catch(e){setSearchError((e as Error).message);}
    finally{setBusy(false);}
  }
  return <section className="panel">
    <div className="row"><div><h2>Real Upstox account</h2><p>Read-only account data · Live orders disabled</p></div>
      <div className="actions">
        {oauth&&!connected&&<button onClick={()=>void authorize()} disabled={busy}>Connect Upstox</button>}
        {oauth&&connected&&<button onClick={()=>void disconnect()} disabled={busy}>Disconnect</button>}
        {configured&&<button onClick={()=>void refresh()} disabled={busy}>Load broker account</button>}
      </div></div>
    {oauthNotice&&<p role="status">{oauthNotice}</p>}
    {!configured&&!oauth&&<p>To view your account, run <code>Start-AstraTrade.cmd --broker</code> in your Windows terminal.</p>}
    {configured&&<form className="actions" onSubmit={search}>
      <label htmlFor="equity-search">Find an NSE company</label>
      <input id="equity-search" value={query} onChange={event=>setQuery(event.target.value)} maxLength={80} placeholder="e.g. Infosys or INFY" required/>
      <button disabled={busy||!query.trim()}>Search</button>
    </form>}
    {searchError&&<p role="alert">{searchError}</p>}
    {configured&&matches&&<ul aria-label="Company search results">{matches.length?matches.map(r=><li key={r.instrument} className="row">
      <span>{r.symbol??r.instrument} · {r.name??r.instrument}</span>
      <button disabled={busy||watchlist.some(row=>row.instrument===r.instrument)} onClick={()=>void watch(r)}>Add to watchlist</button>
    </li>):<li>No NSE cash equity matches.</li>}</ul>}
    {configured&&<div>
      <h3>NSE watchlist</h3>
      {watchError&&<p role="alert">{watchError}</p>}
      {watchlist.length?<>
        <ul>{watchlist.map(row=><li key={row.instrument} className="row"><span>{row.symbol} · {row.name}</span>
          <button disabled={busy} onClick={()=>void watch(row,true)}>Remove {row.symbol}</button></li>)}</ul>
        <form onSubmit={downloadCandles} className="actions">
          <label>Company <select value={selected} onChange={e=>setSelected(e.target.value)} required>
            <option value="">Select equity</option>{watchlist.map(row=><option key={row.instrument} value={row.instrument}>{row.symbol}</option>)}
          </select></label>
          <label>From <input type="date" value={start} onChange={e=>setStart(e.target.value)} required/></label>
          <label>Through <input type="date" value={end} onChange={e=>setEnd(e.target.value)} required/></label>
          <button disabled={busy}>Download historical candles</button>
        </form>
      </>:<p>Search for a company, then add it to the watchlist.</p>}
    </div>}
    {accountError&&<p role="alert">{accountError}</p>}
    {configured&&account&&<>
      {account.profile?.name&&<p>{account.profile.name}</p>}
      <p>Broker-reported cash available to trade <strong>{account.available_cash_inr===null?'—':money(account.available_cash_inr*100)}</strong></p>
      <p>Retrieved {date(account.as_of)}</p>
      {([['NSE holdings',account.holdings],['NSE positions',account.positions]] as const).map(([title,rows])=>
        <div key={title}><h3>{title}</h3>{rows.length?
          <table><thead><tr><th>Company</th><th>Shares</th></tr></thead><tbody>
          {rows.map((row,index)=><tr key={row.instrument+'-'+index}><td>{row.symbol??row.instrument}</td><td>{row.quantity}</td></tr>)}
          </tbody></table>:<p>No {title.toLowerCase()} reported.</p>}</div>)}
      <h3>NSE order book</h3>
      {account.orders?.length?<div className="scroll"><table><thead><tr><th>Company</th><th>Side</th><th>Shares</th><th>Status</th></tr></thead><tbody>
        {account.orders.map(order=><tr key={order.order_id}><td>{order.symbol}</td><td>{order.side}</td><td>{order.quantity}</td><td>{order.status}</td></tr>)}
      </tbody></table></div>:<p>No NSE orders reported.</p>}
    </>}
    <p><a href="https://upstox.com/help-center/my-account/funds-related/">Add funds through Upstox</a></p>
  </section>;
}

function Chart({state,mode}:{state:State;mode:'price'|'equity'}) {
  const host=useRef<HTMLDivElement>(null);
  const handle=useRef<{
    chart:ReturnType<typeof createChart>;
    candles:import('lightweight-charts').ISeriesApi<'Candlestick'>;
    equity:import('lightweight-charts').ISeriesApi<'Area'>;
    fitted:boolean;
  }>(null);
  useEffect(() => {
    if (!host.current) return;
    const chart=createChart(host.current,{autoSize:true,layout:{background:{color:'#121b26'},textColor:'#a3b4c5',attributionLogo:false},
      grid:{vertLines:{color:'#233142'},horzLines:{color:'#233142'}},timeScale:{timeVisible:true}});
    const candles=chart.addSeries(CandlestickSeries,{upColor:'#67e7b6',downColor:'#ee8b86',borderVisible:false,wickUpColor:'#67e7b6',wickDownColor:'#ee8b86'});
    const equity=chart.addSeries(AreaSeries,{lineColor:'#67e7b6',topColor:'#67e7b655',bottomColor:'#67e7b600'});
    handle.current={chart,candles,equity,fitted:false};
    return ()=>chart.remove();
  },[]);
  useEffect(()=>{
    const view=handle.current;
    if (!view) return;
    const time=(s:string)=>Math.floor(Date.parse(s)/1000) as UTCTimestamp;
    const prices=new Map(state.candles.map(([t,o,h,l,c])=>[time(t),{time:time(t),open:o/100,high:h/100,low:l/100,close:c/100}]));
    const values=new Map(state.bars.map(([t,,e])=>[time(t),{time:time(t),value:e/100}]));
    view.candles.setData([...prices.values()]);
    view.equity.setData([...values.values()]);
    if (!view.fitted && prices.size) {view.chart.timeScale().fitContent();view.fitted=true;}
  },[state.bars,state.candles]);
  useEffect(()=>{
    handle.current?.candles.applyOptions({visible:mode==='price'});
    handle.current?.equity.applyOptions({visible:mode==='equity'});
  },[mode]);
  return <div ref={host} className="plot" role="img" aria-label={mode==='price'?'Paper market candlestick chart':'Portfolio equity chart'} />;
}

function Terminal() {
  const [state,setState]=useState<State>();
  const [reports,setReports]=useState<Report[]>([]);
  const [reportError,setReportError]=useState('');
  const [session,setSession]=useState<'loading'|'signedOut'|'ready'>('loading');
  const [mode,setMode]=useState<'price'|'equity'>('price');
  const [message,setMessage]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [password,setPassword]=useState('');
  const upload=useRef<HTMLInputElement>(null);
  useEffect(()=>{
    if (session==='signedOut') return;
    let active=true;
    let timer:ReturnType<typeof setTimeout>;
    const poll=async()=>{
      try {
        const next=await api<State>('state');
        if (active) {
          setState(prior=>prior && JSON.stringify(prior)===JSON.stringify(next)?prior:next);
          setSession('ready');setError('');
        }
      } catch(e) {
        if (active && e instanceof Error) {
          if(e.message==='Sign in to continue'){setState(undefined);setSession('signedOut');}
          else setError(e.message);
        }
      } finally {if(active) timer=setTimeout(poll,1800);}
    };
    void poll();
    return ()=>{active=false;clearTimeout(timer);};
  },[session]);
  async function refreshReports(){
    try{setReports(await api<Report[]>('research'));setReportError('');}
    catch(e){setReportError((e as Error).message);}
  }
  useEffect(()=>{if(session==='ready') void refreshReports();},[session]);
  async function signIn(e:FormEvent){
    e.preventDefault();setBusy(true);setMessage('');
    try {await api('login',{password});setPassword('');setSession('loading');}
    catch(e){setMessage((e as Error).message);}
    finally{setBusy(false);}
  }
  async function control(action:string) {
    if (action==='halt'&&!confirm('Halt all new paper fills in this ledger?')) return;
    setBusy(true);setMessage('');
    try {
      const result=await api<{matches?:boolean}>(action,{});
      if (action==='logout'){setState(undefined);setReports([]);setSession('signedOut');}
      else{setMessage(action==='halt'?'Emergency stop is active.':result.matches?'Paper positions and cash reconcile.':'Ledger mismatch. Paper trading is halted.');setState(await api<State>('state'));}
    }catch(e){setMessage((e as Error).message);}
    finally{setBusy(false);}
  }
  async function startPaper(file?:File) {
    setBusy(true);setMessage('');
    try {
      if (file && file.size > 1_000_000) throw new Error('Choose a CSV file under 1 MB.');
      await api('paper-run',file?{csv:await file.text()}:{});
      setState(await api<State>('state'));
    } catch(e) {setMessage((e as Error).message);}
    finally {setBusy(false);}
  }
  if(session==='signedOut') return <main className="auth"><form className="panel flex flex-col gap-4" onSubmit={signIn}><p className="brand">ASTRATRADE AI</p><h1>Sign in</h1><label htmlFor="password">Terminal password</label><input id="password" type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} required maxLength={256}/><button disabled={busy}>Sign in</button>{message&&<p role="alert">{message}</p>}</form></main>;
  if(!state) return <main aria-busy="true"><p className="brand">ASTRATRADE AI</p><h1>Paper terminal</h1><div className="skeleton"/><p role="status">{error||'Connecting to the local trading service…'}</p></main>;
  return <main>
    <header><div><p className="brand">ASTRATRADE AI</p><h1>Paper terminal</h1><p>{state.broker} · Live orders disabled</p></div>
      <div className="actions"><span className={state.halted?'bad':'good'}>{state.halted?'Trading halted':state.mode==='forward'?'Forward paper':'Paper replay'}</span>{state.password_required&&<button disabled={busy} onClick={()=>void control('logout')}>Sign out</button>}</div></header>
    {error&&<p role="alert">{error}. Showing last available state.</p>}
    {message&&<p role="status" className="notice">{message}</p>}
    <UpstoxAccount configured={state.upstox_account_configured} oauth={state.upstox_oauth_enabled} connected={state.upstox_oauth_connected}/>
    <section className="panel"><div className="row"><div><h2>Run a paper session</h2>
      <p>Start a fresh ₹1,000 simulation with demo data or your own NSE candle CSV.</p></div>
      <div className="actions">
        <button disabled={busy||!!error||state.paper_run.status==='running'} onClick={()=>void startPaper()}>Run demo</button>
        <button disabled={busy||!!error||state.paper_run.status==='running'} onClick={()=>upload.current?.click()}>Replay CSV</button>
        <input ref={upload} type="file" accept=".csv,text/csv" hidden aria-label="Select an NSE candle CSV" onChange={event=>{
          const file=event.target.files?.[0];
          event.target.value='';
          if(file) void startPaper(file);
        }}/>
      </div></div>
      <details><summary>CSV format</summary><p><code>timestamp,instrument,open,close,high,low,volume</code></p>
        <p>Use one NSE equity, a timestamp with a timezone, and chronological rows. High, low, and volume are optional.</p></details>
      {state.paper_run.status==='running'&&<p role="status">Replaying {state.paper_run.processed} / {state.paper_run.total} bars</p>}
      {state.paper_run.status==='complete'&&<p role="status">Replay complete. Review fills and performance below.</p>}
      {state.paper_run.status==='failed'&&<p role="alert">Replay stopped after an engine or reconciliation error.</p>}
    </section>
    <section className="cards" aria-label="Portfolio summary">
      {[
        ['Net liquidation',money(state.bars.at(-1)?.[2]??state.cash)],['Available capital',money(state.cash)],
        ['Realized P&L',money(state.realized)],['Unrealized P&L',money(state.unrealized)],
      ].map(([label,value])=><div className="panel" key={label}><p>{label}</p><strong>{value}</strong></div>)}
    </section>
    <div className="layout">
      <section className="panel chart"><div className="row"><div><h2>Market & equity</h2><p>{state.instrument??'Waiting for paper market data'}</p></div><div className="actions">
        <button aria-pressed={mode==='price'} onClick={()=>setMode('price')}>Candles</button><button aria-pressed={mode==='equity'} onClick={()=>setMode('equity')}>Equity</button></div></div>
        <Chart state={state} mode={mode}/><p className="muted">TradingView Lightweight Charts™ · Copyright © 2025 TradingView, Inc. <a href="https://www.tradingview.com/">TradingView</a></p>
      </section>
      <aside className="panel"><h2>Strategy & risk</h2><dl>
        <dt>Watchlist</dt><dd>{state.instrument??'No instrument'}</dd><dt>Position</dt><dd>{state.quantity} shares</dd>
        <dt>Decision</dt><dd>{state.decision.action}</dd>
        <dt>Signal rationale</dt><dd>{state.decision.reason}</dd><dt>Initial allocation</dt><dd>{money(state.starting_cash)}</dd>
        <dt>Open orders</dt><dd>{state.open_orders.length}</dd><dt>Exposure cap</dt><dd>{pct(state.risk_limits.exposure_bps/10000)}</dd>
        <dt>Daily loss stop</dt><dd>{pct(state.risk_limits.daily_loss_bps/10000)}</dd>
        <dt>Drawdown stop</dt><dd>{pct(state.risk_limits.drawdown_bps/10000)}</dd>
        <dt>Order throttle</dt><dd>{state.risk_limits.orders_per_minute} / min</dd></dl>
        <div className="actions"><button disabled={busy||!!error} onClick={()=>void control('reconcile')}>Reconcile</button>
        <button className="stop" disabled={busy||state.halted||!!error} onClick={()=>void control('halt')}>Emergency stop</button></div>
      </aside>
    </div>
    <div className="layout">
      <section className="panel"><h2>Executed trades</h2><div className="scroll"><table><thead><tr><th>Time (IST)</th><th>Side</th><th>Shares</th><th>Price</th><th>Fee</th></tr></thead><tbody>
        {state.fills.map(([id,q,p,f])=><tr key={id}><td>{date(id)}</td><td className={q>0?'good':'bad'}>{q>0?'Buy':'Sell'}</td><td>{Math.abs(q)}</td><td>{money(p)}</td><td>{money(f)}</td></tr>)}
      </tbody></table></div>{!state.fills.length&&<p>No paper fills yet.</p>}</section>
      <section className="panel"><h2>Performance</h2><dl><dt>Net return</dt><dd>{pct(state.analytics.net_return)}</dd><dt>Maximum drawdown</dt><dd>{pct(state.analytics.max_drawdown)}</dd><dt>Total fills</dt><dd>{state.fill_count}</dd>
        {(['p50_us','p95_us','p99_us'] as const).map((key,i)=><div className="contents" key={key}><dt>{['p50','p95','p99'][i]} paper event latency</dt><dd>{state.latency[key]===null?'—':(state.latency[key]/1000).toFixed(2)+' ms'}</dd></div>)}</dl><p>{state.latency.samples} measured events</p></section>
    </div>
    <section className="panel"><div className="row"><h2>Model comparison & training history</h2><button onClick={()=>void refreshReports()}>Refresh</button></div>
      {reportError&&<p role="alert">{reportError}</p>}
      {reports.length?<div className="scroll"><table><thead><tr><th>Model</th><th>Run (IST)</th><th>Holdout</th><th>Brier</th><th>Net return</th><th>Drawdown</th></tr></thead><tbody>
      {reports.map(r=><tr key={r.id}><td>{r.model}</td><td>{date(r.created_at)}</td><td>{r.holdout_predictions}</td><td>{r.brier_score.toFixed(3)}</td><td>{pct(r.model_strategy.net_return)}</td><td>{pct(r.model_strategy.max_drawdown)}</td></tr>)}
      </tbody></table></div>:<p>No recorded offline runs.</p>}
    </section>
    <section className="panel"><h2>Audit log</h2><div className="scroll"><table><thead><tr><th>Time (IST)</th><th>Event</th><th>Result</th></tr></thead><tbody>
      {state.audit.map(([id,time,event,result])=><tr key={id}><td>{date(time.replace(' ','T')+'Z')}</td><td>{event}</td><td>{result}</td></tr>)}
    </tbody></table></div></section>
  </main>;
}

createRoot(document.getElementById('root')!).render(<Terminal/>);

