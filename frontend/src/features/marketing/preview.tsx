"use client";

import { useId, useState } from "react";
import { Activity, CalendarDays, ChartNoAxesColumn, Link2, Radar } from "lucide-react";

const samples = {
  visibility: { title: "Visibility over time", labels: ["Visibility score", "Detection rate", "Citation rate"], values: ["68/100", "74%", "31%"],
    ticks: [100, 75, 50, 25, 0], trend: [24, 36, 32, 49, 46, 53, 64, 59, 68] },
  competitors: { title: "Tracked brand visibility", labels: ["Tracked brand", "Competitor A", "Competitor B"], values: ["68/100", "53/100", "40/100"],
    ticks: [100, 75, 50, 25, 0], trend: [35, 40, 37, 45, 50, 47, 57, 62, 68] },
  sources: { title: "Provider citations over time", labels: ["Provider citations", "Unique domains", "Owned domains"], values: ["142", "37", "9"],
    ticks: [160, 120, 80, 40, 0], trend: [14, 35, 56, 51, 76, 90, 99, 121, 142] },
} as const;

export function ProductPreview() {
  const [tab, setTab] = useState<keyof typeof samples>("visibility");
  const gradient = useId();
  const selected = samples[tab];
  const points = selected.trend.map((value, index) => [index * 60, 140 * (1 - value / selected.ticks[0])]);
  const line = "M" + points.map(point => point.join(" ")).join(" L");
  return <section className="preview-frame" aria-label="Interactive illustrative dashboard">
    <div className="preview-top"><h2><Activity size={20}/> Brand performance</h2><span className="preview-label">Illustrative data</span></div>
    <div className="preview-tabs" role="group" aria-label="Illustrative report views">
      {([["visibility", "Visibility", Radar], ["competitors", "Competitors", ChartNoAxesColumn], ["sources", "Sources", Link2]] as const).map(([key, label, Icon]) =>
        <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}><Icon size={15}/>{label}</button>)}
    </div>
    <div className="preview-metrics">{selected.labels.map((label, index) => <div key={label}><span>{label}</span><b>{selected.values[index]}</b></div>)}</div>
    <div className="preview-chart">
      <div className="preview-chart-title"><strong>{selected.title}</strong><span><CalendarDays size={14}/> Last 30 days</span></div>
      <div className="preview-grid" aria-hidden="true">
        <div className="preview-scale">{selected.ticks.map(tick => <span key={tick}>{tick}</span>)}</div>
        <div className="preview-line">
          {selected.ticks.map(tick => <span key={tick}/>)}
          <svg viewBox="0 0 480 140" preserveAspectRatio="none" className="preview-chart-art">
            <defs><linearGradient id={gradient} x2="0" y2="1"><stop stopColor="currentColor" stopOpacity=".34"/><stop offset="1" stopColor="currentColor" stopOpacity="0"/></linearGradient></defs>
            <path d={line + " L480 140 L0 140 Z"} fill={`url(#${gradient})`}/>
            <path d={line} fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
          </svg>
        </div>
      </div>
      <div className="preview-dates" aria-hidden="true"><span>Day 1</span><span>Day 10</span><span>Day 20</span><span>Day 30</span></div>
    </div>
  </section>;
}
