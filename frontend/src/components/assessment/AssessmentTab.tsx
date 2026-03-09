import { useState, useEffect } from "react";
import {
  ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine, LineChart, Line, Legend,
} from "recharts";
import {
  fetchMetrics,
  fetchResiduals,
  updateWeights,
  optimizeWeights,
} from "../../api/assessment";
import { useAppStore } from "../../store/appStore";
import type { AssessmentMetrics, ResidualPoint, FactorWeights } from "../../types";

function KpiCard({ label, value, suffix = "", note }: {
  label: string; value: string; suffix?: string; note?: string;
}) {
  return (
    <div className="bg-gray-700 rounded-lg p-4">
      <div className="text-xs text-gray-400 mb-1">{label}</div>
      <div className="text-2xl font-bold text-white">{value}<span className="text-sm text-gray-400 ml-1">{suffix}</span></div>
      {note && <div className="text-xs text-gray-500 mt-1">{note}</div>}
    </div>
  );
}

function WeightSlider({ label, value, onChange }: {
  label: string; value: number; onChange: (v: number) => void;
}) {
  return (
    <div className="mb-3">
      <div className="flex justify-between text-sm mb-1">
        <span className="text-gray-300">{label}</span>
        <span className="text-blue-400 font-mono">{(value * 100).toFixed(0)}%</span>
      </div>
      <input
        type="range"
        min={0} max={100} step={5}
        value={Math.round(value * 100)}
        onChange={(e) => onChange(parseInt(e.target.value) / 100)}
        className="w-full accent-blue-500"
      />
    </div>
  );
}

export default function AssessmentTab() {
  const { weights, setWeights } = useAppStore();
  const [metrics, setMetrics] = useState<AssessmentMetrics | null>(null);
  const [residuals, setResiduals] = useState<ResidualPoint[]>([]);
  const [localWeights, setLocalWeights] = useState<FactorWeights>(weights);
  const [saving, setSaving] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchMetrics()
      .then(setMetrics)
      .catch(() => setError("No assessment data available yet. Need completed games with predictions."));
    fetchResiduals()
      .then(setResiduals)
      .catch(() => {});
  }, []);

  const weightSum = localWeights.efg + localWeights.tov + localWeights.orb + localWeights.ftr;

  const handleSaveWeights = async () => {
    if (Math.abs(weightSum - 1.0) > 0.01) return;
    setSaving(true);
    try {
      await updateWeights(localWeights);
      setWeights(localWeights);
    } finally {
      setSaving(false);
    }
  };

  const handleOptimize = async () => {
    setOptimizing(true);
    try {
      const result = await optimizeWeights();
      setLocalWeights(result.optimal_weights);
    } catch (e: any) {
      setError(e?.response?.data?.detail || "Optimization failed");
    } finally {
      setOptimizing(false);
    }
  };

  return (
    <div className="max-w-6xl">
      <h2 className="text-xl font-bold mb-6">Model Assessment</h2>

      {error && (
        <div className="bg-yellow-900/50 border border-yellow-700 rounded p-3 mb-6 text-sm text-yellow-300">
          {error}
        </div>
      )}

      {/* KPI Cards */}
      {metrics && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 mb-6">
          <KpiCard label="Games Evaluated" value={metrics.games_evaluated.toString()} />
          <KpiCard label="Win Accuracy" value={(metrics.win_accuracy * 100).toFixed(1)} suffix="%" />
          <KpiCard label="Brier Score" value={metrics.brier_score.toFixed(4)} note="Lower = better (0.25 = random)" />
          <KpiCard label="Log Loss" value={metrics.log_loss.toFixed(4)} note="Lower = better" />
          <KpiCard label="Composite R" value={metrics.composite_pearson_r?.toFixed(3) ?? "—"} note="vs actual pt diff" />
        </div>
      )}

      {/* Per-factor error table */}
      {metrics && (
        <div className="bg-gray-800 rounded-lg p-5 mb-6">
          <h3 className="font-semibold mb-4">Per-Factor Error Metrics</h3>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-gray-500 border-b border-gray-700">
                <th className="py-2 px-3 text-left">Factor</th>
                <th className="py-2 px-3 text-center">MAE</th>
                <th className="py-2 px-3 text-center">RMSE</th>
                <th className="py-2 px-3 text-center">Bias</th>
              </tr>
            </thead>
            <tbody>
              {[
                { key: "efg_pct", label: "eFG%" },
                { key: "tov_pct", label: "TOV%" },
                { key: "orb_pct", label: "ORB%" },
                { key: "ftr", label: "FTR" },
              ].map(({ key, label }) => {
                const m = metrics.per_factor[key];
                if (!m) return null;
                return (
                  <tr key={key} className="border-b border-gray-700">
                    <td className="py-2 px-3 text-gray-400">{label}</td>
                    <td className="py-2 px-3 text-center font-mono">{(m.mae * 100).toFixed(2)}%</td>
                    <td className="py-2 px-3 text-center font-mono">{(m.rmse * 100).toFixed(2)}%</td>
                    <td className={`py-2 px-3 text-center font-mono ${m.bias > 0 ? "text-orange-400" : m.bias < 0 ? "text-blue-400" : "text-gray-300"}`}>
                      {m.bias >= 0 ? "+" : ""}{(m.bias * 100).toFixed(2)}%
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Residual scatter chart */}
        {residuals.length > 0 && (
          <div className="bg-gray-800 rounded-lg p-5">
            <h3 className="font-semibold mb-4">Predicted Composite Diff vs Actual Point Diff</h3>
            <ResponsiveContainer width="100%" height={250}>
              <ScatterChart>
                <CartesianGrid stroke="#374151" strokeDasharray="3 3" />
                <XAxis dataKey="predicted_composite_diff" name="Composite Diff" tick={{ fill: "#9CA3AF", fontSize: 11 }} label={{ value: "Predicted Composite Diff", position: "insideBottom", offset: -5, fill: "#9CA3AF", fontSize: 11 }} />
                <YAxis dataKey="actual_point_diff" name="Point Diff" tick={{ fill: "#9CA3AF", fontSize: 11 }} label={{ value: "Actual Pt Diff", angle: -90, position: "insideLeft", fill: "#9CA3AF", fontSize: 11 }} />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} contentStyle={{ background: "#1F2937", border: "1px solid #374151" }} formatter={(v: any) => v.toFixed(3)} />
                <ReferenceLine x={0} stroke="#4B5563" />
                <ReferenceLine y={0} stroke="#4B5563" />
                <Scatter name="Correct" data={residuals.filter((d) => d.correct)} fill="#3B82F6" />
                <Scatter name="Incorrect" data={residuals.filter((d) => !d.correct)} fill="#EF4444" />
              </ScatterChart>
            </ResponsiveContainer>
            <p className="text-xs text-gray-500 mt-2">Blue = correct prediction, Red = incorrect</p>
          </div>
        )}

        {/* Calibration chart */}
        {metrics && metrics.calibration.length > 0 && (
          <div className="bg-gray-800 rounded-lg p-5">
            <h3 className="font-semibold mb-4">Win Probability Calibration</h3>
            <ResponsiveContainer width="100%" height={250}>
              <LineChart data={metrics.calibration}>
                <CartesianGrid stroke="#374151" strokeDasharray="3 3" />
                <XAxis dataKey="predicted_rate" tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} tick={{ fill: "#9CA3AF", fontSize: 11 }} />
                <YAxis tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} domain={[0, 1]} tick={{ fill: "#9CA3AF", fontSize: 11 }} />
                <Tooltip contentStyle={{ background: "#1F2937", border: "1px solid #374151" }} formatter={(v: any) => `${(v * 100).toFixed(1)}%`} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="actual_rate" name="Actual Win Rate" stroke="#3B82F6" dot strokeWidth={2} />
                <Line type="monotone" dataKey="predicted_rate" name="Perfect Calibration" stroke="#6B7280" strokeDasharray="4 4" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* Weight tuning */}
      <div className="bg-gray-800 rounded-lg p-5">
        <h3 className="font-semibold mb-4">Factor Weights</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
          <div>
            <WeightSlider label="eFG% (Shooting)" value={localWeights.efg} onChange={(v) => setLocalWeights({ ...localWeights, efg: v })} />
            <WeightSlider label="TOV% (Turnovers)" value={localWeights.tov} onChange={(v) => setLocalWeights({ ...localWeights, tov: v })} />
            <WeightSlider label="ORB% (Rebounding)" value={localWeights.orb} onChange={(v) => setLocalWeights({ ...localWeights, orb: v })} />
            <WeightSlider label="FTR (Free Throws)" value={localWeights.ftr} onChange={(v) => setLocalWeights({ ...localWeights, ftr: v })} />
            <div className={`text-sm ${Math.abs(weightSum - 1.0) > 0.01 ? "text-red-400" : "text-green-400"}`}>
              Sum: {(weightSum * 100).toFixed(0)}% {Math.abs(weightSum - 1.0) > 0.01 ? "(must equal 100%)" : "✓"}
            </div>
          </div>
          <div className="flex flex-col gap-3">
            <button
              onClick={handleSaveWeights}
              disabled={saving || Math.abs(weightSum - 1.0) > 0.01}
              className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded font-medium text-sm"
            >
              {saving ? "Saving..." : "Save Weights"}
            </button>
            <button
              onClick={handleOptimize}
              disabled={optimizing}
              className="px-4 py-2 bg-purple-700 hover:bg-purple-600 disabled:opacity-50 rounded font-medium text-sm"
            >
              {optimizing ? "Running grid search..." : "Find Optimal Weights"}
            </button>
            <p className="text-xs text-gray-500">
              "Find Optimal" runs a grid search over all valid weight combinations
              (0.05 step) to minimize Brier score on historical data.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
