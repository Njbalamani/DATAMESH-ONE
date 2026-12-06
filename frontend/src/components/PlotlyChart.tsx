import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

export function PlotlyChart({
  data,
  layout,
  className = "h-80",
}: {
  data: Array<Record<string, unknown>>;
  layout?: Record<string, unknown>;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    const mergedLayout = {
      autosize: true,
      margin: { l: 40, r: 20, t: 30, b: 40 },
      paper_bgcolor: "transparent",
      plot_bgcolor: "transparent",
      font: { family: "Inter, Segoe UI, sans-serif", color: "#334155", size: 12 },
      ...layout,
    };
    Plotly.react(ref.current, data, mergedLayout, {
      responsive: true,
      displayModeBar: false,
    });
    return () => {
      if (ref.current) Plotly.purge(ref.current);
    };
  }, [data, layout]);

  return <div ref={ref} className={className} />;
}
