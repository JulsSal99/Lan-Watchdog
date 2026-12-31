import type { LinkTestSample } from "../../models/dashboard";

interface LinkQualityChartProps {
  samples: LinkTestSample[];
}

export default function LinkQualityChart({
  samples
}: LinkQualityChartProps) {
  const latencies = samples.flatMap((sample) =>
    sample.latency_ms === null ? [] : [sample.latency_ms]
  );
  const maxLatency = Math.ceil(Math.max(10, ...latencies) / 5) * 5;
  const left = 40;
  const right = 590;
  const top = 14;
  const bottom = 106;
  const step = samples.length > 1
    ? (right - left) / (samples.length - 1)
    : 0;
  const points = samples.map((sample, index) => {
    const x = samples.length > 1 ? left + index * step : (left + right) / 2;
    const y = sample.latency_ms === null
      ? bottom
      : bottom - (sample.latency_ms / maxLatency) * (bottom - top);
    return { sample, x, y };
  });

  const segments: string[] = [];
  let segment = "";
  points.forEach(({ sample, x, y }) => {
    if (sample.latency_ms === null) {
      if (segment) segments.push(segment);
      segment = "";
      return;
    }
    segment += `${segment ? " L" : "M"} ${x.toFixed(1)} ${y.toFixed(1)}`;
  });
  if (segment) segments.push(segment);

  const gridValues = [maxLatency, maxLatency / 2, 0];
  return (
    <div className="link-chart-wrap">
      <svg
        className="link-quality-chart"
        viewBox="0 0 620 145"
        role="img"
        aria-label="Latenza e pacchetti persi nei ping in tempo reale"
      >
        <title>Andamento della latenza del test ping</title>
        <desc>
          Ogni punto corrisponde a un ping; i simboli rossi indicano pacchetti
          persi.
        </desc>
        {gridValues.map((value) => {
          const y = bottom - (value / maxLatency) * (bottom - top);
          return (
            <g key={value}>
              <line className="link-chart-grid" x1={left} x2={right} y1={y} y2={y} />
              <text className="link-chart-axis" x={left - 7} y={y + 3} textAnchor="end">
                {value} ms
              </text>
            </g>
          );
        })}
        {segments.map((path, index) => (
          <path className="link-chart-line" d={path} key={index} />
        ))}
        {points.map(({ sample, x, y }, index) => (
          <g key={sample.sequence}>
            {sample.latency_ms === null ? (
              <path
                className="link-chart-lost"
                d={`M ${x - 3} ${bottom - 3} l 6 6 m -6 0 l 6 -6`}
              />
            ) : (
              <circle className="link-chart-point" cx={x} cy={y} r={3.5}>
                <title>
                  Ping {sample.sequence}: {sample.latency_ms.toFixed(2)} ms
                </title>
              </circle>
            )}
            {(samples.length <= 12 ||
              index === 0 ||
              index === samples.length - 1 ||
              sample.sequence % 10 === 0) && (
              <text className="link-chart-axis" x={x} y={bottom + 20} textAnchor="middle">
                {sample.sequence}
              </text>
            )}
          </g>
        ))}
      </svg>
      <div className="link-chart-legend">
        <span><i className="link-chart-key" /> Latenza</span>
        <span><i className="link-chart-key lost" /> Perso</span>
      </div>
    </div>
  );
}
