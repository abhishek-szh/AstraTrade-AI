import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AreaSeries, createChart } from 'lightweight-charts';
import './style.css';

const asMoney = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
const money = paise => asMoney.format(paise / 100);
const date = new Intl.DateTimeFormat('en-IN', {dateStyle:'medium', timeStyle:'short', timeZone:'Asia/Kolkata'});

function EquityChart({ bars }) {
  const host = useRef(null);
  const series = useRef(null);
  const chart = useRef(null);
  const fitted = useRef(false);
  useEffect(() => {
    const instance = createChart(host.current, {
      autoSize: true,
      layout: { background: { color: '#101922' }, textColor: '#a1b0bf', attributionLogo: false },
      grid: { vertLines: {color:'#21313d'}, horzLines: {color:'#21313d'} },
      timeScale: { timeVisible:true, borderColor:'#273847' },
      rightPriceScale: { borderColor:'#273847' }
    });
    chart.current = instance;
    series.current = instance.addSeries(AreaSeries, {
      lineColor:'#65e2b5', topColor:'#65e2b550', bottomColor:'#65e2b502',
      priceFormat:{type:'custom', formatter:value => asMoney.format(value)},
    });
    return () => instance.remove();
  }, []);
  useEffect(() => {
    const points = new Map();
    for (const [time, , equity] of bars) points.set(Math.floor(Date.parse(time) / 1000), equity / 100);
    series.current.setData([...points].map(([time, value]) => ({time, value})));
    if (points.size && !fitted.current) {
      chart.current.timeScale().fitContent();
      fitted.current = true;
    }
  }, [bars]);
  return <div className="plot" ref={host} aria-label="Paper account equity chart" />;
}

async function request(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`Dashboard request failed (${response.status}).`);
  return response.json();
}

function App() {
  const [state, setState] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    let timer;
    async function refresh() {
      try {
        const next = await request('/api/state');
        if (active) { setState(next); setError(''); }
      } catch (err) {
        if (active) setError(err.message);
      } finally {
        if (active) timer = setTimeout(refresh, 1000);
      }
    }
    refresh();
    return () => { active = false; clearTimeout(timer); };
  }, []);
  async function control(action) {
    if (action === 'halt' && !window.confirm('Stop new paper fills for this session?')) return;
    setBusy(true);
    try {
      const result = await request('/api/' + action, {method:'POST', headers:{'X-Astra-Control':'1'}});
      setNotice(action === 'halt' ? 'Paper trading halted. Positions remain open.'
        : result.matches ? 'Cash and position match the fill ledger.' : 'Ledger mismatch. Paper trading halted.');
      setState(await request('/api/state'));
    } catch (err) { setNotice(err.message); }
    finally { setBusy(false); }
  }
  const equity = state?.bars.at(-1)?.[2] ?? state?.cash;
  return <main>
    <header><div><div className="brand">ASTRATRADE AI</div><h1>Paper trading</h1></div>
      <span className={state?.halted || error ? 'status halted' : 'status'}>{error ? 'Disconnected' : !state ? 'Connecting' : state.halted ? 'Halted' : 'Ready'}</span></header>
    {error && <p role="alert">{error} {state && 'Showing the last available snapshot.'}</p>}
    <section className="metrics" aria-label="Paper account">
      {[['Net liquidation value', equity === undefined ? '—' : money(equity)], ['Cash', state ? money(state.cash) : '—'],
        ['Shares held', state?.quantity ?? '—'], ['Total fills', state?.fill_count ?? '—']].map(([label, value]) =>
        <div className="card" key={label}><span>{label}</span><strong>{value}</strong></div>)}
    </section>
    <section className="panel"><div className="panelTop"><div><h2>Account equity</h2>
      <p>{state?.instrument ?? 'Waiting for a market-data event'}</p></div>
      <div className="controls"><button disabled={!state || !!error || busy} onClick={() => control('reconcile')}>Reconcile</button>
      <button className="stop" disabled={!state || !!error || busy || state.halted} onClick={() => control('halt')}>Emergency stop</button></div></div>
      {notice && <p role="status" className="notice">{notice}</p>}
      <EquityChart bars={state?.bars ?? []} />
      <footer>TradingView Lightweight Charts™ · Copyright © 2025 TradingView, Inc. <a href="https://www.tradingview.com/">TradingView</a></footer>
    </section>
    <section className="panel"><div className="panelTop"><h2>Recent fills</h2></div>
      {state?.fills.length ? <div className="scroll"><table><thead><tr><th>Time (IST)</th><th>Side</th><th>Shares</th><th>Price</th><th>Fees</th></tr></thead>
        <tbody>{state.fills.map(([id, qty, price, fee]) => <tr key={id}><td>{date.format(new Date(id))}</td>
          <td className={qty > 0 ? 'buy' : 'sell'}>{qty > 0 ? 'Buy' : 'Sell'}</td><td>{Math.abs(qty)}</td><td>{money(price)}</td><td>{money(fee)}</td></tr>)}</tbody></table></div>
        : <p className="empty">No fills in this session.</p>}
    </section>
  </main>;
}

createRoot(document.getElementById('root')).render(<App />);

