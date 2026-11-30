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

type EventItem = {
  event_id: number;
  article_id: string;
  company: string | null;
  symbol: string | null;
  sector: string | null;
  event_type: string;
  event_description: string;
  summary: string;
  importance: string;
  source: string | null;
  event_date: string | null;
  provider: string;
  model: string;
  confidence: number;
};

type EventsResponse = { total: number; items: EventItem[] };
type Statistics = { total: number; high: number; categories: Record<string, number>; companies: Record<string, number> };

const API_BASE = import.meta.env.VITE_API_BASE || "/api";

export default function FinancialEvents() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [stats, setStats] = useState<Statistics>({ total: 0, high: 0, categories: {}, companies: {} });
  const [timeline, setTimeline] = useState<Array<{ date: string; count: number }>>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [symbol, setSymbol] = useState("");
  const [sector, setSector] = useState("");
  const [importance, setImportance] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<EventItem | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (category) params.set("category", category);
    if (symbol) params.set("symbol", symbol);
    if (sector) params.set("sector", sector);
    if (importance) params.set("importance", importance);
    try {
      const [eventsResponse, statsResponse, timelineResponse] = await Promise.all([
        fetch(`${API_BASE}/events?${params}`),
        fetch(`${API_BASE}/events/statistics`),
        fetch(`${API_BASE}/events/timeline`),
      ]);
      if (!eventsResponse.ok || !statsResponse.ok || !timelineResponse.ok) throw new Error("API request failed");
      const eventsData: EventsResponse = await eventsResponse.json();
      setEvents(eventsData.items);
      setStats(await statsResponse.json());
      setTimeline((await timelineResponse.json()).items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load financial events");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [category, symbol, sector, importance]);

  const categoryData = useMemo(
    () => Object.entries(stats.categories).map(([name, count]) => ({ name, count })),
    [stats.categories],
  );
  const companyData = useMemo(
    () => Object.entries(stats.companies).slice(0, 10).map(([name, count]) => ({ name, count })),
    [stats.companies],
  );

  return (
    <main>
      <header>
        <div>
          <p className="eyebrow">Phase 3 · Ticket 3.2</p>
          <h1>Financial Events</h1>
        </div>
        <button onClick={() => fetch(`${API_BASE}/events/analyze/run`, { method: "POST" }).then(load)}>
          Analyze stored news
        </button>
      </header>

      {error && <div className="alert">{error}</div>}

      <section className="kpis">
        <article><span>Events detected</span><strong>{stats.total}</strong></article>
        <article><span>High importance</span><strong>{stats.high}</strong></article>
        <article><span>Categories</span><strong>{Object.keys(stats.categories).length}</strong></article>
        <article><span>Companies</span><strong>{Object.keys(stats.companies).length}</strong></article>
      </section>

      <section className="filters">
        <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search headlines or companies" />
        <button onClick={load}>Search</button>
        <select value={category} onChange={(event) => setCategory(event.target.value)}>
          <option value="">All categories</option>
          {Object.keys(stats.categories).map((item) => <option key={item}>{item}</option>)}
        </select>
        <input value={symbol} onChange={(event) => setSymbol(event.target.value.toUpperCase())} placeholder="Ticker" />
        <input value={sector} onChange={(event) => setSector(event.target.value)} placeholder="Sector" />
        <select value={importance} onChange={(event) => setImportance(event.target.value)}>
          <option value="">All importance</option><option>High</option><option>Medium</option><option>Low</option>
        </select>
      </section>

      <section className="charts">
        <article>
          <h2>Events by category</h2>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={categoryData}>
              <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" hide /><YAxis allowDecimals={false} />
              <Tooltip /><Bar dataKey="count" fill="#2563eb" />
            </BarChart>
          </ResponsiveContainer>
        </article>
        <article>
          <h2>Events over time</h2>
          <ResponsiveContainer width="100%" height={260}>
            <LineChart data={timeline}>
              <CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" /><YAxis allowDecimals={false} />
              <Tooltip /><Line type="monotone" dataKey="count" stroke="#0f766e" />
            </LineChart>
          </ResponsiveContainer>
        </article>
        <article>
          <h2>Events by company</h2>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={companyData} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" /><XAxis type="number" allowDecimals={false} /><YAxis type="category" dataKey="name" width={70} />
              <Tooltip /><Bar dataKey="count" fill="#7c3aed" />
            </BarChart>
          </ResponsiveContainer>
        </article>
      </section>

      <section className="table-section">
        <h2>Detected events</h2>
        {loading ? <p>Loading…</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>Company</th><th>Ticker</th><th>Event</th><th>Importance</th><th>Confidence</th><th>Source</th></tr></thead>
              <tbody>
                {events.map((item) => (
                  <tr key={item.event_id} onClick={() => setSelected(item)}>
                    <td>{item.event_date ? item.event_date.slice(0, 10) : "—"}</td>
                    <td>{item.company || "—"}</td><td>{item.symbol || "—"}</td>
                    <td>{item.event_type}</td><td><b className={item.importance.toLowerCase()}>{item.importance}</b></td>
                    <td>{Math.round((item.confidence || 0) * 100)}%</td><td>{item.source || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!events.length && <p className="empty">No events detected. Run the batch analysis to analyze stored news.</p>}
          </div>
        )}
      </section>

      {selected && (
        <aside className="details">
          <button className="close" onClick={() => setSelected(null)}>Close</button>
          <p className="eyebrow">{selected.event_type}</p>
          <h2>{selected.company || selected.symbol || "Financial event"}</h2>
          <p>{selected.summary}</p>
          <dl>
            <dt>Importance</dt><dd>{selected.importance}</dd>
            <dt>Confidence</dt><dd>{Math.round(selected.confidence * 100)}%</dd>
            <dt>Provider/model</dt><dd>{selected.provider} / {selected.model}</dd>
            <dt>Source</dt><dd>{selected.source || "—"}</dd>
          </dl>
        </aside>
      )}
    </main>
  );
}
