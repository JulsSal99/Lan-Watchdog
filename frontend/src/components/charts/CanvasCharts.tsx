import { useEffect, useRef } from "react";
import type { DependencyList } from "react";
import { palette } from "../../lib/constants.js";
import type { ChartSeries } from "../../models/dashboard";

function drawLineChart(
  canvas: HTMLCanvasElement,
  datasets: ChartSeries[],
  fixedRange: boolean
) {
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  const width = rect.width;
  const height = rect.height;
  const margin = { left: 37, right: 10, top: 12, bottom: 27 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const values = datasets.flatMap((series) =>
    series.values.filter(
      (value): value is number => value !== null && Number.isFinite(value)
    )
  );
  if (!values.length) {
    ctx.fillStyle = "#718096";
    ctx.font = "11px system-ui";
    ctx.textAlign = "center";
    ctx.fillText("Nessuna misurazione disponibile", width / 2, height / 2);
    return;
  }
  const min = fixedRange ? 0 : Math.min(0, ...values);
  let max = fixedRange ? 1 : Math.max(...values);
  if (max === min) max = min + 1;
  ctx.lineWidth = 1;
  ctx.font = "9px system-ui";
  ctx.textAlign = "right";
  for (let index = 0; index <= 4; index += 1) {
    const y = margin.top + (index / 4) * plotHeight;
    const label = max - (index / 4) * (max - min);
    ctx.strokeStyle = "#263449";
    ctx.beginPath();
    ctx.moveTo(margin.left, y);
    ctx.lineTo(width - margin.right, y);
    ctx.stroke();
    ctx.fillStyle = "#74849a";
    ctx.fillText(
      fixedRange ? (label >= 0.5 ? "UP" : "DOWN") : label.toFixed(0),
      margin.left - 7,
      y + 3
    );
  }
  const pointCount = Math.max(1, ...datasets.map((series) => series.values.length));
  for (let index = 0; index < 5; index += 1) {
    const pointIndex = Math.min(
      pointCount - 1,
      Math.round((index / 4) * (pointCount - 1))
    );
    const x = margin.left + (index / 4) * plotWidth;
    const timestamp = datasets.find(
      (series) => series.timestamps[pointIndex]
    )?.timestamps[pointIndex];
    ctx.fillStyle = "#74849a";
    ctx.textAlign = index === 0 ? "left" : index === 4 ? "right" : "center";
    ctx.fillText(
      timestamp
        ? new Intl.DateTimeFormat("it-IT", {
            hour: "2-digit",
            minute: "2-digit"
          }).format(new Date(timestamp))
        : "",
      x,
      height - 7
    );
  }
  datasets.forEach((series, seriesIndex) => {
    ctx.strokeStyle = series.color || palette[seriesIndex % palette.length];
    ctx.lineWidth = fixedRange ? 1.8 : 2;
    ctx.beginPath();
    let drawing = false;
    series.values.forEach((value, index) => {
      if (value === null || !Number.isFinite(value)) {
        drawing = false;
        return;
      }
      const x =
        margin.left +
        (index / Math.max(1, pointCount - 1)) * plotWidth;
      const y = margin.top + ((max - value) / (max - min)) * plotHeight;
      if (!drawing) {
        ctx.moveTo(x, y);
        drawing = true;
      } else {
        ctx.lineTo(x, y);
      }
    });
    ctx.stroke();
  });
}

function drawComparison(canvas: HTMLCanvasElement, series: ChartSeries[]): void {
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  const width = rect.width;
  const height = rect.height;
  const margin = { left: 38, right: 12, top: 12, bottom: 25 };
  const values = series.map((item) => {
    const valid = item.values.filter(
      (value): value is number => value !== null && Number.isFinite(value)
    );
    return valid.length
      ? valid.reduce((sum, value) => sum + value, 0) / valid.length
      : null;
  });
  const max = Math.max(1, ...values.filter((value) => value !== null)) * 1.15;
  ctx.font = "9px system-ui";
  for (let index = 0; index <= 3; index += 1) {
    const y = margin.top + (index / 3) * (height - margin.top - margin.bottom);
    ctx.strokeStyle = "#263449";
    ctx.beginPath();
    ctx.moveTo(margin.left, y);
    ctx.lineTo(width - margin.right, y);
    ctx.stroke();
    ctx.fillStyle = "#74849a";
    ctx.textAlign = "right";
    ctx.fillText(
      (max * (1 - index / 3)).toFixed(0),
      margin.left - 7,
      y + 3
    );
  }
  const step =
    (width - margin.left - margin.right) / Math.max(1, series.length);
  series.forEach((item, index) => {
    const value = values[index];
    const x = margin.left + step * (index + 0.5);
    const barHeight =
      value === null
        ? 0
        : (value / max) * (height - margin.top - margin.bottom);
    ctx.fillStyle = item.color;
    if (barHeight) {
      const barWidth = Math.min(36, step * 0.48);
      ctx.fillRect(
        x - Math.min(18, step * 0.24),
        height - margin.bottom - barHeight,
        barWidth,
        barHeight
      );
    }
    ctx.fillStyle = "#98a8bc";
    ctx.textAlign = "center";
    ctx.fillText(
      item.device.name.length > 12
        ? `${item.device.name.slice(0, 11)}…`
        : item.device.name,
      x,
      height - 7
    );
    if (value !== null) {
      ctx.fillStyle = "#d7e2ef";
      ctx.fillText(
        value.toFixed(1),
        x,
        height - margin.bottom - barHeight - 5
      );
    }
  });
  if (!values.some((value) => value !== null)) {
    ctx.fillStyle = "#718096";
    ctx.textAlign = "center";
    ctx.fillText("Nessuna misurazione disponibile", width / 2, height / 2);
  }
}

function useCanvasDraw(
  drawChart: (canvas: HTMLCanvasElement) => void,
  dependencies: DependencyList
) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const draw = () => drawChart(canvas);
    draw();
    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", draw);
      return () => window.removeEventListener("resize", draw);
    }
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, dependencies);
  return canvasRef;
}

interface LineChartProps {
  datasets: ChartSeries[];
  fixedRange: boolean;
  label: string;
}

export function LineChart({
  datasets,
  fixedRange,
  label
}: LineChartProps) {
  const canvasRef = useCanvasDraw(
    (canvas) => drawLineChart(canvas, datasets, fixedRange),
    [datasets, fixedRange]
  );
  return <canvas ref={canvasRef} aria-label={label} />;
}

interface ComparisonChartProps {
  series: ChartSeries[];
}

export function ComparisonChart({ series }: ComparisonChartProps) {
  const canvasRef = useCanvasDraw(
    (canvas) => drawComparison(canvas, series),
    [series]
  );
  return <canvas ref={canvasRef} aria-label="Confronto della latenza media" />;
}
