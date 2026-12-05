import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { AminoAcidComposition, SequenceAnalysis } from "../api";

const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, style: "percent" });
const formatPercentage = (value: number) => percent.format(value / 100);
const ratioColors = [
  "#39dceb", "#5b8cff", "#37e2b5", "#d2ee73", "#e5a2f1", "#78bfff", "#ffc373",
  "#a5a3ff", "#43bca3", "#e9869f", "#779ef2", "#78e478", "#f6a779", "#cbb1ff",
  "#5ed0f2", "#f2dd84", "#70a1c3", "#c290d4", "#ffa49c", "#63ca81",
];
const chartTick = { fill: "#9bb0be", fontSize: 11 };
const tooltipStyle = { background: "#0d1e28", borderColor: "#295363", borderRadius: 8 };

export function SequenceResults({ result }: { result: SequenceAnalysis }) {
  const metrics = [
    { label: "序列长度", value: number.format(result.length), unit: "aa", hint: "标准氨基酸残基" },
    { label: "理论分子量", value: number.format(result.molecular_weight_da), unit: "Da", hint: "基于平均原子质量" },
    { label: "理论等电点", value: number.format(result.isoelectric_point), unit: "", hint: "pI" },
    { label: "疏水性指数", value: number.format(result.gravy), unit: "", hint: "GRAVY · Kyte–Doolittle" },
    { label: "不稳定指数", value: number.format(result.instability_index), unit: "", hint: "基于序列的估算" },
    { label: "芳香族比例", value: formatPercentage(result.aromaticity_percentage), unit: "", hint: "F、W、Y 占序列的比例" },
  ];

  return (
    <div className="sequence-results">
      <section aria-labelledby="sequence-metrics-heading">
        <div className="sequence-section-heading">
          <h2 id="sequence-metrics-heading">序列统计与理化性质</h2>
          <span className="sequence-source">Biopython {result.biopython_version} · ProtParam</span>
        </div>
        <dl className="sequence-metrics">
          {metrics.map(({ label, value, unit, hint }) => (
            <div className="panel metric-card" key={label}>
              <dt>{label}</dt>
              <dd><strong>{value}</strong>{unit && <span> {unit}</span>}</dd>
              <dd className="metric-hint">{hint}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="composition-charts">
        <CompositionChart composition={result.composition} />
        <RatioChart composition={result.composition} length={result.length} />
      </div>
      <section className="panel dashboard-card" aria-labelledby="composition-table-heading">
        <h2 id="composition-table-heading">20 种标准氨基酸明细</h2>
        <div className="composition-table">
          <table aria-labelledby="composition-table-heading">
            <thead>
              <tr><th scope="col">残基</th><th scope="col">数量</th><th scope="col">比例</th></tr>
            </thead>
            <tbody>
              {result.composition.map(({ residue, count, percentage }) => (
                <tr key={residue}>
                  <th scope="row"><code>{residue}</code></th>
                  <td>{number.format(count)}</td>
                  <td>{formatPercentage(percentage)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function CompositionChart({ composition }: { composition: AminoAcidComposition[] }) {
  return (
    <section className="panel dashboard-card" aria-labelledby="composition-chart-heading">
      <h2 id="composition-chart-heading">氨基酸组成</h2>
      <p className="muted composition-unit">残基数量</p>
      <div className="composition-chart-scroll">
        <div className="composition-chart">
          <ResponsiveContainer width="100%" height={224}>
            <BarChart data={composition} margin={{ left: 0, right: 8, top: 8, bottom: 0 }}>
              <CartesianGrid stroke="#23404b" vertical={false} strokeDasharray="3 4" />
              <XAxis dataKey="residue" tick={chartTick} tickLine={false} axisLine={false} interval={0} />
              <YAxis tick={chartTick} tickLine={false} axisLine={false} allowDecimals={false} width={44} />
              <Tooltip cursor={{ fill: "rgb(57 220 235 / 9%)" }} contentStyle={tooltipStyle}
                itemStyle={{ color: "#e7f3f8" }} />
              <Bar dataKey="count" name="残基数" fill="#39dceb" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </section>
  );
}

function RatioChart({ composition, length }: { composition: AminoAcidComposition[]; length: number }) {
  const present = composition.filter(({ count }) => count > 0)
    .sort((a, b) => b.count - a.count)
    .map((item, index) => ({ ...item, fill: ratioColors[index] }));

  return (
    <section className="panel dashboard-card" aria-labelledby="ratio-chart-heading">
      <h2 id="ratio-chart-heading">氨基酸比例分布</h2>
      <div className="ratio-chart">
        <ResponsiveContainer width="100%" height={190}>
          <PieChart>
            <Pie data={present} nameKey="residue" dataKey="percentage"
              innerRadius="57%" outerRadius="84%" isAnimationActive={false} stroke="#10212a">
              {present.map(({ residue, fill }) => <Cell key={residue} fill={fill} />)}
            </Pie>
            <Tooltip contentStyle={tooltipStyle} itemStyle={{ color: "#e7f3f8" }}
              formatter={(value, residue) => [formatPercentage(Number(value ?? 0)), residue]} />
          </PieChart>
        </ResponsiveContainer>
        <div className="ratio-center" aria-hidden="true"><strong>{number.format(length)}</strong><span>残基</span></div>
      </div>
      <ul className="ratio-legend" aria-label={present.length > 5 ? "比例最高的 5 种残基" : "图例"}>
        {present.slice(0, 5).map(({ residue, percentage, fill }) => (
          <li key={residue}>
            <span style={{ background: fill }} aria-hidden="true" />
            <code>{residue}</code> {formatPercentage(percentage)}
          </li>
        ))}
      </ul>
    </section>
  );
}
