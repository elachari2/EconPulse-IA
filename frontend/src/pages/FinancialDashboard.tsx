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

type Insight = {
  insight_id: string;
  scope_type: string;
  scope: string;
  category: string;
  title: string;
  explanation: string;
  importance: string;
  period_start: string | null;
  period_end: string | null;
  metrics: Record<string, unknown>;
  sources: Array<Record<string, unknown>>;
};

type Overview = {
  kpis: {
    companies_tracked: number;
    news_analyzed: number;
    average_sentiment: number | null;
    events_detected: number;
    important_events: number;
    companies_with_sentiment_changes: number;
  };
  sentiment_overview: {
    positive: number;
    negative: number;
    neutral: number;
    unannotated: number;
    average_score: number | null;
    trend: Array<{ date: string; average_score: number }>;
  };
  events_summary: {
    total: number;
    high_importance: number;
    distribution: Record<string, number>;
  };
  sector_context: Array<{
    sector: string;
    average_sentiment: number | null;
  }>;
  company_overview: Array<{
    symbol: string;
    name: string;
    sector: string;
    news_count: number;
    average_sentiment: number | null;
    event_count: number;
    latest_close: number | null;
    rsi_14: number | null;
  }>;
  market_indicators: {
    companies: Array<{
      symbol: string;
      latest_close: number | null;
      rsi_14: number | null;
      sma_20: number | null;
      sma_50: number | null;
      historical_volatility: number | null;
    }>;
  };
  key_insights: Insight[];
  period: { start: string | null; end: string | null };
  generated_at: string;
};

export default function FinancialDashboard() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [sectors, setSectors] = useState<string[]>([]);
  const [sector, setSector] = useState("");
  const [symbol, setSymbol] = useState("");
  const [companies, setCompanies] = useState<Array<{ symbol: string; name: string }>>([]);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    const params = new URLSearchParams();
    if (sector) params.set("sector", sector);
    if (symbol) params.set("symbol", symbol);
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    try {
      const response = await fetch(`${API_BASE}/financial-intelligence/overview?${params}`);
      if (!response.ok) throw new Error("Unable to load financial intelligence");
      setOverview(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load financial intelligence");
      setOverview(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    Promise.all([
      fetch(`${API_BASE}/market/symbols`).then((response) => response.json()),
      fetch(`${API_BASE}/intelligence/sectors/compare`).then((response) => response.json()),
    ])
      .then(([marketSymbols, sectorData]) => {
        setCompanies(
          (marketSymbols.items || []).map((item: { symbol: string; name: string }) => ({
            symbol: item.symbol,
            name: item.name,
          })),
        );
        setSectors((sectorData.items || []).map((item: { sector: string }) => item.sector));
      })
      .catch(() => setError("Unable to load dashboard filters"));
  }, []);

  useEffect(() => {
    load();
  }, [sector, symbol]);

  const newsDistribution = useMemo(() => {
    if (!overview) return [];
    return [
      { name: "Positive", count: overview.sentiment_overview.positive },
      { name: "Negative", count: overview.sentiment_overview.negative },
      { name: "Neutral", count: overview.sentiment_overview.neutral },
      { name: "Unannotated", count: overview.sentiment_overview.unannotated },
    ];
  }, [overview]);

  const eventDistribution = useMemo(
    () => overview
      ? Object.entries(overview.events_summary.distribution).map(([name, count]) => ({ name, count }))
      : [],
    [overview],
  );

  const sectorSentiment = useMemo(
    () => overview
      ? overview.sector_context.map((item) => ({
          sector: item.sector,
          average_sentiment: item.average_sentiment ?? 0,
        }))
      : [],
    [overview],
  );

  const companyComparison = useMemo(
    () => overview
      ? overview.company_overview.map((item) => ({
          symbol: item.symbol,
          average_sentiment: item.average_sentiment ?? 0,
          news_count: item.news_count,
          event_count: item.event_count,
        }))
      : [],
    [overview],
  );

  return (
    <main className="dashboard">
      <header>
        <div>
          <p className="eyebrow">EconPulse AI · Phase 3</p>
          <h1>Financial Intelligence Dashboard</h1>
          <p className="dashboard-date">
            {overview?.generated_at
              ? `Generated ${new Date(overview.generated_at).toLocaleString()}`
              : "Loading generated intelligence"}
          </p>
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      <section className="filters dashboard-filters">
        <select value={sector} onChange={(event) => {
          setSector(event.target.value);
          setSymbol("");
        }}>
          <option value="">All sectors</option>
          {sectors.map((item) => <option key={item} value={item}>{item}</option>)}
        </select>
        <select value={symbol} onChange={(event) => setSymbol(event.target.value)}>
          <option value="">All companies</option>
          {companies
            .filter((item) => !sector || overview?.company_overview.some((company) => company.symbol === item.symbol && company.sector === sector))
            .map((item) => <option key={item.symbol} value={item.symbol}>{item.symbol} — {item.name}</option>)}
        </select>
        <input type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
        <input type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
        <button onClick={load} disabled={loading}>{loading ? "Loading…" : "Apply"}</button>
      </section>

      {loading ? <p>Loading…</p> : overview && (
        <>
          <section className="kpis dashboard-kpis">
            <article><span>Companies tracked</span><strong>{overview.kpis.companies_tracked}</strong></article>
            <article><span>News analyzed</span><strong>{overview.kpis.news_analyzed}</strong></article>
            <article><span>Average sentiment</span><strong>{overview.kpis.average_sentiment == null ? "No data" : overview.kpis.average_sentiment.toFixed(2)}</strong></article>
            <article><span>Events detected</span><strong>{overview.kpis.events_detected}</strong></article>
            <article><span>Important events</span><strong>{overview.kpis.important_events}</strong></article>
            <article><span>Sentiment changes</span><strong>{overview.kpis.companies_with_sentiment_changes}</strong></article>
          </section>

          <section className="charts dashboard-charts">
            <article className="wide-chart">
              <h2>Global sentiment trend</h2>
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={overview.sentiment_overview.trend}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" minTickGap={35} />
                  <YAxis domain={[-1, 1]} />
                  <Tooltip />
                  <Line type="monotone" dataKey="average_score" stroke="#2563eb" dot={false} name="Average sentiment" />
                </LineChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>News distribution</h2>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={newsDistribution}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" /><YAxis allowDecimals={false} />
                  <Tooltip /><Bar dataKey="count" fill="#2563eb" />
                </BarChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Sentiment by sector</h2>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={sectorSentiment} layout="vertical">
                  <CartesianGrid strokeDasharray="3 3" /><XAxis type="number" domain={[-1, 1]} /><YAxis type="category" dataKey="sector" width={125} />
                  <Tooltip /><Bar dataKey="average_sentiment" fill="#0f766e" />
                </BarChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Events by category</h2>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={eventDistribution}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" hide /><YAxis allowDecimals={false} />
                  <Tooltip /><Bar dataKey="count" fill="#7c3aed" />
                </BarChart>
              </ResponsiveContainer>
            </article>
            <article>
              <h2>Company comparison</h2>
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={companyComparison}>
                  <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="symbol" /><YAxis domain={[-1, 1]} />
                  <Tooltip /><Bar dataKey="average_sentiment" fill="#d97706" />
                </BarChart>
              </ResponsiveContainer>
            </article>
          </section>

          <section className="intelligence-feed">
            <div>
              <h2>Intelligence feed</h2>
              <p>Explainable observations derived from the available news, events and market indicators.</p>
            </div>
            {overview.key_insights.length ? (
              <div className="feed-list">
                {overview.key_insights.map((insight) => (
                  <article key={insight.insight_id} className={`feed-item ${insight.importance.toLowerCase()}`}>
                    <div className="feed-heading">
                      <span className="insight-category">{insight.category}</span>
                      <b>{insight.importance}</b>
                    </div>
                    <h3>{insight.title}</h3>
                    <p>{insight.explanation}</p>
                    <small>
                      {insight.scope_type}: {insight.scope}
                      {insight.period_start ? ` · ${insight.period_start}` : ""}
                      {insight.period_end ? ` → ${insight.period_end}` : ""}
                    </small>
                    <details>
                      <summary>Metrics and sources</summary>
                      <pre>{JSON.stringify({ metrics: insight.metrics, sources: insight.sources }, null, 2)}</pre>
                    </details>
                  </article>
                ))}
              </div>
            ) : (
              <p className="empty">No validated insights are available for the current filters.</p>
            )}
          </section>
        </>
      )}
    </main>
  );
}
