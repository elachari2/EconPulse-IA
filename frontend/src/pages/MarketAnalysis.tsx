import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type SymbolItem = {
  symbol: string;
  name: string;
  sector: string;
  industry: string;
};

type IndicatorItem = {
  date: string;
  close: number | null;
  daily_return: number | null;
  sma_20: number | null;
  sma_50: number | null;
  ema_20: number | null;
  rsi_14: number | null;
  macd: number | null;
  macd_signal: number | null;
  macd_histogram: number | null;
  historical_volatility: number | null;
  open: number | null;
  high: number | null;
  low: number | null;
  volume: number | null;
};

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

export default function MarketAnalysis() {
  const [symbols, setSymbols] = useState<SymbolItem[]>([]);
  const [symbol, setSymbol] = useState("AAPL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [items, setItems] = useState<IndicatorItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    const params = new URLSearchParams();
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    try {
      const response = await fetch(`${API_BASE}/market/combined/${symbol}?${params}`);
      if (!response.ok) throw new Error("Unable to load market indicators");
      const data = await response.json();
      setItems(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load market indicators");
      setItems([]);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetch(`${API_BASE}/market/symbols`)
      .then((response) => response.json())
      .then((data) => {
        setSymbols(data.items);
        if (data.items?.length && !data.items.some((item: SymbolItem) => item.symbol === symbol)) {
          setSymbol(data.items[0].symbol);
        }
      })
      .catch(() => setSymbols([]));
  }, []);

  useEffect(() => {
    load();
  }, [symbol]);

  const summary = useMemo(() => {
    const latest = items.length ? items[items.length - 1] : undefined;
    return {
      close: latest?.close ?? null,
      rsi: latest?.rsi_14 ?? null,
      volatility: latest?.historical_volatility ?? null,
      macd: latest?.macd ?? null,
    };
  }, [items]);

  const chartData = useMemo(
    () => items.map((item) => ({
      ...item,
      date: item.date.slice(0, 10),
      daily_return: item.daily_return == null ? null : item.daily_return * 100,
      historical_volatility: item.historical_volatility == null ? null : item.historical_volatility * 100,
    })),
    [items],
  );

  const company = symbols.find((item) => item.symbol === symbol);

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Phase 3 · Ticket 3.3</p>
          <h1>Market Analysis</h1>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <section className="filters market-filters">
        <select value={symbol} onChange={(event) => setSymbol(event.target.value)}>
          {symbols.map((item) => (
            <option key={item.symbol} value={item.symbol}>
              {item.symbol} — {item.name}
            </option>
          ))}
        </select>
        <input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
        <input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
        <button onClick={load} disabled={loading}>{loading ? "Calculating…" : "Apply"}</button>
      </section>

      <section className="kpis">
        <article><span>Company</span><strong className="kpi-text">{company?.name || symbol}</strong></article>
        <article><span>Latest close</span><strong>{summary.close == null ? "—" : summary.close.toFixed(2)}</strong></article>
        <article><span>RSI 14</span><strong>{summary.rsi == null ? "—" : summary.rsi.toFixed(2)}</strong></article>
        <article><span>Annualized volatility</span><strong>{summary.volatility == null ? "—" : `${(summary.volatility * 100).toFixed(2)}%`}</strong></article>
      </section>

      <section className="charts market-charts">
        <article className="wide-chart">
          <h2>Price, SMA 20, SMA 50 and EMA 20</h2>
          <ResponsiveContainer width="100%" height={330}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" minTickGap={40} />
              <YAxis domain={["auto", "auto"]} />
              <Tooltip />
              <Line type="monotone" dataKey="close" stroke="#172033" dot={false} name="Close" />
              <Line type="monotone" dataKey="sma_20" stroke="#2563eb" dot={false} name="SMA 20" />
              <Line type="monotone" dataKey="sma_50" stroke="#d97706" dot={false} name="SMA 50" />
              <Line type="monotone" dataKey="ema_20" stroke="#7c3aed" dot={false} name="EMA 20" />
            </LineChart>
          </ResponsiveContainer>
        </article>
        <article>
          <h2>RSI 14</h2>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" hide />
              <YAxis domain={[0, 100]} />
              <Tooltip />
              <Line type="monotone" dataKey="rsi_14" stroke="#dc2626" dot={false} name="RSI 14" />
            </LineChart>
          </ResponsiveContainer>
        </article>
        <article>
          <h2>MACD</h2>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="date" hide />
              <YAxis domain={["auto", "auto"]} />
              <Tooltip />
              <Line type="monotone" dataKey="macd" stroke="#2563eb" dot={false} name="MACD" />
              <Line type="monotone" dataKey="macd_signal" stroke="#0f766e" dot={false} name="Signal" />
              <Line type="monotone" dataKey="macd_histogram" stroke="#d97706" dot={false} name="Histogram" />
            </LineChart>
          </ResponsiveContainer>
        </article>
      </section>

      <section className="table-section">
        <h2>OHLCV and indicators</h2>
        {loading ? <p>Loading…</p> : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th><th>Close</th><th>Daily return</th><th>SMA 20</th>
                  <th>SMA 50</th><th>EMA 20</th><th>RSI 14</th><th>Volatility</th>
                </tr>
              </thead>
              <tbody>
                {chartData.slice(-100).reverse().map((item) => (
                  <tr key={item.date}>
                    <td>{item.date}</td>
                    <td>{item.close?.toFixed(2) ?? "—"}</td>
                    <td>{item.daily_return == null ? "—" : `${item.daily_return.toFixed(2)}%`}</td>
                    <td>{item.sma_20?.toFixed(2) ?? "—"}</td>
                    <td>{item.sma_50?.toFixed(2) ?? "—"}</td>
                    <td>{item.ema_20?.toFixed(2) ?? "—"}</td>
                    <td>{item.rsi_14?.toFixed(2) ?? "—"}</td>
                    <td>{item.historical_volatility == null ? "—" : `${item.historical_volatility.toFixed(2)}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!chartData.length && <p className="empty">No market data available for this selection.</p>}
          </div>
        )}
      </section>
    </main>
  );
}
