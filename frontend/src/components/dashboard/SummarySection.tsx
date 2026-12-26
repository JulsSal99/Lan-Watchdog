import { duration, localTime, percent } from "../../lib/format.js";
import type { SummaryResponse } from "../../models/dashboard";

interface SummarySectionProps {
  summary: SummaryResponse | null;
}

export default function SummarySection({ summary }: SummarySectionProps) {
  return (
    <section aria-labelledby="summaryTitle">
      <div className="section-heading">
        <div><p className="eyebrow">DISPONIBILITÀ</p><h2 id="summaryTitle">Riepilogo</h2></div>
        <span className="muted">Calcolato sul tempo effettivamente osservato</span>
      </div>
      <div className="summary-grid">
        <article className="summary-card"><span className="summary-label">Uptime oggi</span><strong>{percent(summary?.daily_uptime_percent)}</strong><span className="summary-foot">Media sui periodi osservati</span></article>
        <article className="summary-card"><span className="summary-label">Uptime questo mese</span><strong>{percent(summary?.monthly_uptime_percent)}</strong><span className="summary-foot">Media sui periodi osservati</span></article>
        <article className="summary-card"><span className="summary-label">Disconnessioni oggi</span><strong>{summary ? String(summary.daily_disconnections) : "—"}</strong><span className="summary-foot">Transizioni a DOWN</span></article>
        <article className="summary-card"><span className="summary-label">Interruzioni osservate oggi</span><strong>{summary && summary.daily_observed_seconds > 0 ? duration(summary.daily_interruption_seconds) : "—"}</strong><span className="summary-foot">Somma dei tempi osservati</span></article>
        <article className="summary-card summary-last"><span className="summary-label">Ultimo evento</span><strong>{summary?.last_event ? `${summary.last_event.device_name} · ${summary.last_event.event_type}` : "Nessun evento"}</strong><span className="summary-foot">{localTime(summary?.last_event?.started_at, true)}</span></article>
      </div>
    </section>
  );
}
