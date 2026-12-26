import { ComparisonChart, LineChart } from "../charts/CanvasCharts.tsx";
import type { ChartSeries, HistoryRange } from "../../models/dashboard";

interface HistorySectionProps {
  chartSeries: ChartSeries[];
  range: HistoryRange;
  onRangeChange: (range: HistoryRange) => void;
}

export default function HistorySection({
  chartSeries,
  range,
  onRangeChange
}: HistorySectionProps) {
  return (
    <section aria-labelledby="historyTitle">
      <div className="section-heading">
        <div><p className="eyebrow">ANDAMENTO</p><h2 id="historyTitle">Storico misurazioni</h2></div>
        <label className="select-wrap"><span className="sr-only">Intervallo grafici</span>
          <select value={range} onChange={(event) => onRangeChange(event.target.value as HistoryRange)}>
            <option value="1h">Ultima ora</option>
            <option value="6h">Ultime 6 ore</option>
            <option value="24h">Ultime 24 ore</option>
          </select>
        </label>
      </div>
      <div className="chart-grid">
        <article className="panel chart-panel chart-wide">
          <div className="panel-heading"><div><h3>Latenza nel tempo</h3><p>Media per intervallo, in millisecondi</p></div><span className="chart-unit">ms</span></div>
          <div className="canvas-wrap"><LineChart datasets={chartSeries} fixedRange={false} label="Grafico della latenza nel tempo" /></div>
          <div className="legend">{chartSeries.map((item) => <span className="legend-item" key={item.device.id}><i className="legend-swatch" style={{ background: item.color }} />{item.device.name}</span>)}</div>
        </article>
        <article className="panel chart-panel">
          <div className="panel-heading"><div><h3>Confronto latenza</h3><p>Media nell’intervallo selezionato</p></div></div>
          <div className="canvas-wrap"><ComparisonChart series={chartSeries} /></div>
        </article>
        <article className="panel chart-panel">
          <div className="panel-heading"><div><h3>Storico stati</h3><p>UP e DOWN nel tempo</p></div><div className="state-key"><span className="up-key">UP</span><span className="down-key">DOWN</span></div></div>
          <div className="canvas-wrap"><LineChart datasets={chartSeries.map((item) => ({ ...item, values: item.states }))} fixedRange label="Grafico storico degli stati" /></div>
        </article>
      </div>
    </section>
  );
}
