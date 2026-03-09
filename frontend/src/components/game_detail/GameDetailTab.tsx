import { useState, useEffect } from "react";
import { useAppStore } from "../../store/appStore";
import {
  fetchPrediction,
  fetchActuals,
  fetchRoster,
  updatePlayerAvailability,
  recalculatePrediction,
} from "../../api/predictions";
import type {
  GamePrediction,
  GameActuals,
  RosterResponse,
  FourFactors,
  PlayerFactors,
} from "../../types";

function pct(v: number | null, decimals = 1): string {
  if (v === null || v === undefined) return "—";
  return `${(v * 100).toFixed(decimals)}%`;
}

function num(v: number | null, decimals = 3): string {
  if (v === null || v === undefined) return "—";
  return v.toFixed(decimals);
}

function FactorsRow({
  label,
  home_pred,
  away_pred,
  home_actual,
  away_actual,
  asPct = false,
  lowerBetter = false,
}: {
  label: string;
  home_pred: number | null;
  away_pred: number | null;
  home_actual: number | null;
  away_actual: number | null;
  asPct?: boolean;
  lowerBetter?: boolean;
}) {
  const fmt = (v: number | null) => (asPct ? pct(v) : num(v));
  const better = (a: number | null, b: number | null) => {
    if (a === null || b === null) return null;
    return lowerBetter ? a < b : a > b;
  };

  return (
    <tr className="border-b border-gray-700">
      <td className="py-2 px-3 text-gray-400 text-sm">{label}</td>
      <td className={`py-2 px-3 text-center text-sm font-mono ${better(home_pred, away_pred) ? "text-green-400" : "text-gray-300"}`}>
        {fmt(home_pred)}
      </td>
      <td className={`py-2 px-3 text-center text-sm font-mono ${
        home_actual === null ? "text-gray-600"
        : better(home_actual, away_actual) ? "text-green-400 font-semibold"
        : "text-blue-300"
      }`}>
        {fmt(home_actual)}
      </td>
      <td className={`py-2 px-3 text-center text-sm font-mono ${better(away_pred, home_pred) ? "text-green-400" : "text-gray-300"}`}>
        {fmt(away_pred)}
      </td>
      <td className={`py-2 px-3 text-center text-sm font-mono ${
        away_actual === null ? "text-gray-600"
        : better(away_actual, home_actual) ? "text-green-400 font-semibold"
        : "text-blue-300"
      }`}>
        {fmt(away_actual)}
      </td>
    </tr>
  );
}

function PlayerRow({
  player,
  gameId,
  onUpdate,
}: {
  player: PlayerFactors;
  gameId: string;
  onUpdate: () => void;
}) {
  const [available, setAvailable] = useState(player.is_available);
  const [overrideMin, setOverrideMin] = useState<string>(
    player.override_minutes?.toString() ?? ""
  );
  const [saving, setSaving] = useState(false);

  const save = async () => {
    setSaving(true);
    try {
      await updatePlayerAvailability(
        gameId,
        player.player_db_id,
        available,
        overrideMin !== "" ? parseFloat(overrideMin) : null
      );
      onUpdate();
    } finally {
      setSaving(false);
    }
  };

  return (
    <tr className={`border-b border-gray-800 text-sm ${!available ? "opacity-50" : ""}`}>
      <td className="py-1.5 px-2">
        <input
          type="checkbox"
          checked={available}
          onChange={(e) => { setAvailable(e.target.checked); }}
          className="mr-2"
        />
        {player.full_name}
        {player.position && <span className="ml-1 text-gray-500 text-xs">({player.position})</span>}
      </td>
      <td className="py-1.5 px-2 text-center">
        <input
          type="number"
          value={overrideMin}
          onChange={(e) => setOverrideMin(e.target.value)}
          placeholder={player.expected_minutes?.toFixed(1) ?? "—"}
          className="w-16 bg-gray-800 border border-gray-600 rounded px-1.5 py-0.5 text-xs text-center"
        />
      </td>
      <td className="py-1.5 px-2 text-center font-mono text-xs">
        {player.factors ? pct(player.factors.efg_pct) : "—"}
      </td>
      <td className="py-1.5 px-2 text-center font-mono text-xs">
        {player.factors ? pct(player.factors.tov_pct) : "—"}
      </td>
      <td className="py-1.5 px-2 text-center font-mono text-xs">
        {player.factors ? pct(player.factors.orb_pct) : "—"}
      </td>
      <td className="py-1.5 px-2 text-center font-mono text-xs">
        {player.factors ? num(player.factors.ftr) : "—"}
      </td>
      <td className="py-1.5 px-2 text-center text-xs text-gray-500">
        {player.games_used ?? "—"}
      </td>
      <td className="py-1.5 px-2">
        <button
          onClick={save}
          disabled={saving}
          className="px-2 py-0.5 bg-blue-700 hover:bg-blue-600 disabled:opacity-50 rounded text-xs"
        >
          {saving ? "..." : "Save"}
        </button>
      </td>
    </tr>
  );
}

function RosterTable({
  players,
  teamName,
  gameId,
  onUpdate,
}: {
  players: PlayerFactors[];
  teamName: string;
  gameId: string;
  onUpdate: () => void;
}) {
  return (
    <div className="overflow-x-auto">
      <h4 className="text-sm font-semibold text-gray-300 mb-2">{teamName}</h4>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-gray-500 border-b border-gray-700">
            <th className="py-1 px-2 text-left">Player</th>
            <th className="py-1 px-2">Exp Min</th>
            <th className="py-1 px-2">eFG%</th>
            <th className="py-1 px-2">TOV%</th>
            <th className="py-1 px-2">ORB%</th>
            <th className="py-1 px-2">FTR</th>
            <th className="py-1 px-2">G</th>
            <th className="py-1 px-2"></th>
          </tr>
        </thead>
        <tbody>
          {players.map((p) => (
            <PlayerRow key={p.player_db_id} player={p} gameId={gameId} onUpdate={onUpdate} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function GameDetailTab() {
  const selectedGameId = useAppStore((s) => s.selectedGameId);
  const config = useAppStore((s) => s.config);
  const [prediction, setPrediction] = useState<GamePrediction | null>(null);
  const [actuals, setActuals] = useState<GameActuals | null>(null);
  const [roster, setRoster] = useState<RosterResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [recalculating, setRecalculating] = useState(false);

  const rollingN = config?.rolling_n ?? 10;

  const loadData = async (id: string) => {
    setLoading(true);
    try {
      const [pred, rost] = await Promise.all([
        fetchPrediction(id, { rolling_n: rollingN }),
        fetchRoster(id, rollingN),
      ]);
      setPrediction(pred);
      setRoster(rost);
      if (pred.game_status === "final") {
        try {
          const act = await fetchActuals(id);
          setActuals(act);
        } catch { setActuals(null); }
      }
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (selectedGameId) loadData(selectedGameId);
  }, [selectedGameId]);

  const handleRecalculate = async () => {
    if (!selectedGameId) return;
    setRecalculating(true);
    try {
      const pred = await recalculatePrediction(selectedGameId, rollingN);
      setPrediction(pred);
      const rost = await fetchRoster(selectedGameId, rollingN);
      setRoster(rost);
    } finally {
      setRecalculating(false);
    }
  };

  if (!selectedGameId) {
    return (
      <div className="text-center text-gray-400 py-16">
        Select a game from the Games tab to view details.
      </div>
    );
  }

  if (loading) {
    return <div className="text-center text-gray-400 py-16">Loading game data...</div>;
  }

  if (!prediction) {
    return <div className="text-center text-gray-400 py-16">No prediction data available.</div>;
  }

  const { home_team, away_team } = prediction;
  const homeWp = prediction.win_probability_home;
  const isFinal = prediction.game_status === "final";

  return (
    <div className="max-w-6xl">
      {/* Header */}
      <div className="bg-gray-800 rounded-lg p-5 mb-6">
        <div className="flex items-center justify-between mb-4">
          <span className="text-sm text-gray-400">
            {new Date(prediction.game_date + "T12:00:00").toLocaleDateString("en-US", {
              weekday: "long", year: "numeric", month: "long", day: "numeric",
            })}
          </span>
          <div className="flex items-center gap-2">
            {prediction.staleness_warning && (
              <span className="text-xs bg-yellow-900 text-yellow-300 px-2 py-0.5 rounded-full">
                Stale prediction — refresh recommended
              </span>
            )}
            <span className={`text-xs px-2 py-0.5 rounded-full ${isFinal ? "bg-green-900 text-green-300" : "bg-gray-700 text-gray-400"}`}>
              {isFinal ? "Final" : prediction.game_status}
            </span>
          </div>
        </div>

        <div className="flex items-center justify-center gap-8 mb-4">
          <div className="text-center">
            <div className="text-2xl font-bold">{away_team.abbreviation}</div>
            <div className="text-xs text-gray-400">{away_team.full_name} (Away)</div>
            {isFinal && actuals && (
              <div className="text-3xl font-bold mt-1">{/* Score from games tab */}</div>
            )}
          </div>
          <div className="text-gray-500">@</div>
          <div className="text-center">
            <div className="text-2xl font-bold">{home_team.abbreviation}</div>
            <div className="text-xs text-gray-400">{home_team.full_name} (Home)</div>
          </div>
        </div>

        {/* Win probability bar */}
        <div>
          <div className="flex justify-between text-xs text-gray-400 mb-1">
            <span>{away_team.abbreviation}: {((1 - homeWp) * 100).toFixed(1)}%</span>
            <span>Predicted winner: <strong className="text-white">{prediction.predicted_winner === "home" ? home_team.abbreviation : away_team.abbreviation}</strong></span>
            <span>{home_team.abbreviation}: {(homeWp * 100).toFixed(1)}%</span>
          </div>
          <div className="h-3 bg-gray-700 rounded-full overflow-hidden flex">
            <div className="h-full bg-blue-600" style={{ width: `${(1 - homeWp) * 100}%` }} />
            <div className="h-full bg-orange-600" style={{ width: `${homeWp * 100}%` }} />
          </div>
          <div className="flex justify-between text-xs text-gray-600 mt-0.5">
            <span>{away_team.abbreviation}</span>
            <span>{home_team.abbreviation}</span>
          </div>
        </div>
      </div>

      {/* Four Factors comparison */}
      <div className="bg-gray-800 rounded-lg p-5 mb-6">
        <div className="flex items-center justify-between mb-3">
          <h3 className="font-semibold">Four Factors</h3>
          <button
            onClick={handleRecalculate}
            disabled={recalculating}
            className="px-3 py-1 bg-blue-700 hover:bg-blue-600 disabled:opacity-50 rounded text-sm"
          >
            {recalculating ? "Recalculating..." : "Recalculate"}
          </button>
        </div>
        <table className="w-full">
          <thead>
            <tr className="text-xs text-gray-500 border-b border-gray-700">
              <th className="py-2 px-3 text-left">Factor</th>
              <th className="py-2 px-3 text-center">{home_team.abbreviation} Pred</th>
              <th className="py-2 px-3 text-center text-blue-400">{home_team.abbreviation} Actual</th>
              <th className="py-2 px-3 text-center">{away_team.abbreviation} Pred</th>
              <th className="py-2 px-3 text-center text-blue-400">{away_team.abbreviation} Actual</th>
            </tr>
          </thead>
          <tbody>
            <FactorsRow
              label="eFG%" asPct
              home_pred={prediction.home.factors.efg_pct}
              away_pred={prediction.away.factors.efg_pct}
              home_actual={actuals?.home.efg_pct ?? null}
              away_actual={actuals?.away.efg_pct ?? null}
            />
            <FactorsRow
              label="TOV%" asPct lowerBetter
              home_pred={prediction.home.factors.tov_pct}
              away_pred={prediction.away.factors.tov_pct}
              home_actual={actuals?.home.tov_pct ?? null}
              away_actual={actuals?.away.tov_pct ?? null}
            />
            <FactorsRow
              label="ORB%" asPct
              home_pred={prediction.home.factors.orb_pct}
              away_pred={prediction.away.factors.orb_pct}
              home_actual={actuals?.home.orb_pct ?? null}
              away_actual={actuals?.away.orb_pct ?? null}
            />
            <FactorsRow
              label="FTR"
              home_pred={prediction.home.factors.ftr}
              away_pred={prediction.away.factors.ftr}
              home_actual={actuals?.home.ftr ?? null}
              away_actual={actuals?.away.ftr ?? null}
            />
            <FactorsRow
              label="Composite"
              home_pred={prediction.home.composite}
              away_pred={prediction.away.composite}
              home_actual={actuals?.home.composite ?? null}
              away_actual={actuals?.away.composite ?? null}
            />
          </tbody>
        </table>
        {actuals && (
          <div className="mt-3 text-xs text-gray-400">
            <span className="text-blue-400">Blue</span> = actual results.{" "}
            {actuals.actual_winner && (
              <span>Actual winner: <strong className="text-white">{actuals.actual_winner === "home" ? home_team.abbreviation : away_team.abbreviation}</strong></span>
            )}
          </div>
        )}
      </div>

      {/* Player Rosters */}
      {roster && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-gray-800 rounded-lg p-5">
            <RosterTable
              players={roster.home_players}
              teamName={`${home_team.full_name} (Home)`}
              gameId={selectedGameId}
              onUpdate={() => loadData(selectedGameId)}
            />
          </div>
          <div className="bg-gray-800 rounded-lg p-5">
            <RosterTable
              players={roster.away_players}
              teamName={`${away_team.full_name} (Away)`}
              gameId={selectedGameId}
              onUpdate={() => loadData(selectedGameId)}
            />
          </div>
        </div>
      )}
    </div>
  );
}
