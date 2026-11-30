import { useEffect, useState } from "react";
import FinancialEvents from "./pages/FinancialEvents";
import MarketAnalysis from "./pages/MarketAnalysis";
import { CompanyIntelligence, SectorIntelligence } from "./pages/IntelligencePages";
import FinancialDashboard from "./pages/FinancialDashboard";

export default function App() {
  const [page, setPage] = useState<"dashboard" | "events" | "market" | "company" | "sector">(
    window.location.hash === "#market"
      ? "market"
      : window.location.hash === "#company"
        ? "company"
        : window.location.hash === "#sector"
          ? "sector"
          : window.location.hash === "#events"
            ? "events"
            : "dashboard",
  );

  function navigate(next: "dashboard" | "events" | "market" | "company" | "sector") {
    setPage(next);
    window.location.hash = next;
  }

  useEffect(() => {
    const handleHashChange = () => {
      if (window.location.hash === "#market") setPage("market");
      else if (window.location.hash === "#company") setPage("company");
      else if (window.location.hash === "#sector") setPage("sector");
      else if (window.location.hash === "#events") setPage("events");
      else setPage("dashboard");
    };
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  return (
    <>
      <nav className="app-nav">
        <strong>EconPulse</strong>
        <button className={page === "dashboard" ? "active" : ""} onClick={() => navigate("dashboard")}>
          Financial Intelligence
        </button>
        <button className={page === "events" ? "active" : ""} onClick={() => navigate("events")}>
          Financial Events
        </button>
        <button className={page === "market" ? "active" : ""} onClick={() => navigate("market")}>
          Market Analysis
        </button>
        <button className={page === "company" ? "active" : ""} onClick={() => navigate("company")}>
          Company Intelligence
        </button>
        <button className={page === "sector" ? "active" : ""} onClick={() => navigate("sector")}>
          Sector Intelligence
        </button>
      </nav>
      {page === "dashboard" && <FinancialDashboard />}
      {page === "events" && <FinancialEvents />}
      {page === "market" && <MarketAnalysis />}
      {page === "company" && <CompanyIntelligence />}
      {page === "sector" && <SectorIntelligence />}
    </>
  );
}
