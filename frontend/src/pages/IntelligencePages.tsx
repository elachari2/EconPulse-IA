import { useEffect, useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

type SymbolItem = { symbol: string; name: string; sector: string; industry: string };
type Sentiment = {
  analyzed_news: number;
  positive: number;
  negative: number;
  neutral: number;
  average_score: number | null;
  trend: Array<{ date: string; average_score: number }>;
  status: string;
};

export function CompanyIntelligence() {
  const [symbols, setSymbols] = useState<SymbolItem[]>([]);
  const [symbol, setSymbol] = useState("AAPL");
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(selected: string) {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/intelligence/company/${selected}`);
      if (!response.ok) throw new Error("Unable to load company intelligence");
      setData(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load company intelligence");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetch(`${API_BASE}/market/symbols`)
      .then((response) => response.json())
      .then((result) => {
        setSymbols(result.items || []);
        if (result.items?.length) {
          setSymbol(result.items[0].symbol);
          load(result.items[0].symbol);
        }
      })
      .catch(() => setError("Unable to load companies"));
  }, []);

  useEffect(() => {
    if (symbol) load(symbol);
  }, [symbol]);

  const sentiment: Sentiment | undefined = data?.sentiment;
  const distribution = sentiment ? [
    { name: "Positive", count: sentiment.positive },
    { name: "Negative", count: sentiment.negative },
    { name: "Neutral", count: sentiment.neutral },
  ] : [];

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Phase 3 · Ticket 3.4</p>
          <h1>Company Intelligence</h1>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}
      <section className="filters intelligence-filters">
        <select value={symbol} onChange={(event) => setSymbol(event.target.value)}>
          {symbols.map((item) => (
            <option key={item.symbol} value={item.symbol}>{item.symbol} — {item.name}</option>
          ))}
        </select>
      </section>

      {loading ? <p>Loading…</p> : data && (
        <>
          <section className="kpis">
            <article><span>Company</span><strong className="kpi-text">{data.profile.name || symbol}</strong></article>
            <article><span>News articles</span><strong>{data.news_count}</strong></article>
            <article><span>Detected events</span><strong>{data.events.reduce((sum: number, item: any) => sum + item.count, 0)}</strong></article>
            <article><span>Average sentiment</span><strong>{sentiment?.average_score == null ? "No data" : sentiment.average_score.toFixed(2)}</strong></article>
          </section>

          <section className="charts">
            <article>
              <h2>Sentiment distribution</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={distribution}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" /><YAxis allowDecimals={false} />
                  <Tooltip /><Bar dataKey="count" fill="#2563eb" />
                </BarChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Sentiment trend</h2>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={sentiment?.trend || []}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" minTickGap={35} /><YAxis domain={[-1, 1]} />
                  <Tooltip /><Line type="monotone" dataKey="average_score" stroke="#0f766e" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Detected events</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.events}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="event_type" hide /><YAxis allowDecimals={false} />
                  <Tooltip /><Bar dataKey="count" fill="#7c3aed" />
                </BarChart>
              </ResponsiveContainer>
            </article>
          </section>

          <section className="table-section">
            <h2>Company summary</h2>
            <p>{data.summary}</p>
            <dl className="intelligence-details">
              <dt>Ticker</dt><dd>{symbol}</dd>
              <dt>Sector</dt><dd>{data.profile.sector || "—"}</dd>
              <dt>Industry</dt><dd>{data.profile.industry || "—"}</dd>
              <dt>Latest close</dt><dd>{data.technical.latest_close?.toFixed(2) || "—"}</dd>
              <dt>RSI 14</dt><dd>{data.technical.rsi_14?.toFixed(2) || "—"}</dd>
              <dt>MACD</dt><dd>{data.technical.macd?.toFixed(4) || "—"}</dd>
            </dl>
          </section>
        </>
      )}
    </main>
  );
}

export function SectorIntelligence() {
  const [sectors, setSectors] = useState<string[]>([]);
  const [sector, setSector] = useState("Technology");
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load(selected: string) {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE}/intelligence/sector/${encodeURIComponent(selected)}`);
      if (!response.ok) throw new Error("Unable to load sector intelligence");
      setData(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load sector intelligence");
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetch(`${API_BASE}/intelligence/sectors/compare`)
      .then((response) => response.json())
      .then((result) => {
        const items = result.items || [];
        setSectors(items.map((item: any) => item.sector));
        if (items.length) {
          setSector(items[0].sector);
          load(items[0].sector);
        }
      })
      .catch(() => setError("Unable to load sectors"));
  }, []);

  useEffect(() => {
    if (sector) load(sector);
  }, [sector]);

  const companies = useMemo(
    () => (data?.companies || []).map((item: any) => ({ ...item, average_sentiment: item.average_sentiment ?? 0 })),
    [data],
  );

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Phase 3 · Ticket 3.4</p>
          <h1>Sector Intelligence</h1>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}
      <section className="filters intelligence-filters">
        <select value={sector} onChange={(event) => setSector(event.target.value)}>
          {sectors.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
      </section>

      {loading ? <p>Loading…</p> : data && (
        <>
          <section className="kpis">
            <article><span>Sector</span><strong className="kpi-text">{data.sector}</strong></article>
            <article><span>Companies</span><strong>{data.company_count}</strong></article>
            <article><span>News articles</span><strong>{data.news_count}</strong></article>
            <article><span>Average sentiment</span><strong>{data.sentiment.average_score == null ? "No data" : data.sentiment.average_score.toFixed(2)}</strong></article>
          </section>

          <section className="charts">
            <article>
              <h2>Sentiment trend</h2>
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={data.sentiment.trend || []}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" minTickGap={35} /><YAxis domain={[-1, 1]} />
                  <Tooltip /><Line type="monotone" dataKey="average_score" stroke="#0f766e" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Events by category</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={data.events}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="event_type" hide /><YAxis allowDecimals={false} />
                  <Tooltip /><Bar dataKey="count" fill="#2563eb" />
                </BarChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Company sentiment ranking</h2>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={companies} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" /><XAxis type="number" domain={[-1, 1]} /><YAxis type="category" dataKey="symbol" width={55} />
                  <Tooltip /><Bar dataKey="average_sentiment" fill="#7c3aed" />
                </BarChart>
              </ResponsiveContainer>
            </article>
          </section>

          <section className="table-section">
            <h2>Sector companies</h2>
            <p>{data.summary}</p>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Company</th><th>Ticker</th><th>News</th><th>Events</th><th>Sentiment</th><th>RSI 14</th><th>Latest close</th></tr></thead>
                <tbody>
                  {data.companies.map((item: any) => (
                    <tr key={item.symbol}>
                      <td>{item.name || "—"}</td><td>{item.symbol}</td><td>{item.news_count}</td>
                      <td>{item.event_count}</td>
                      <td>{item.average_sentiment == null ? "No data" : item.average_sentiment.toFixed(2)}</td>
                      <td>{item.rsi_14?.toFixed(2) || "—"}</td>
                      <td>{item.latest_close?.toFixed(2) || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </main>
  );
}
