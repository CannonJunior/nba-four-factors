import { useState, useEffect } from "react";
import { fetchGames, refreshGames } from "../../api/games";
import { useAppStore } from "../../store/appStore";
import type { GameSummary } from "../../types";

function TeamLogo({ teamId, abbr }: { teamId: number; abbr: string }) {
  return (
    <img
      src={`https://cdn.nba.com/logos/nba/${teamId}/global/L/logo.svg`}
      alt={abbr}
      width={32}
      height={32}
      onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
      className="flex-shrink-0"
    />
  );
}

function GameCard({ game }: { game: GameSummary }) {
  const selectGame = useAppStore((s) => s.selectGame);
  const isFinal = game.status === "final";
  const wp = game.win_probability_home;
  const awayWins = isFinal && game.away_score! > game.home_score!;
  const homeWins = isFinal && game.home_score! > game.away_score!;

  return (
    <div
      className="bg-gray-800 rounded-lg p-3 cursor-pointer hover:bg-gray-700 transition-colors border border-gray-700"
      onClick={() => selectGame(game.game_id)}
    >
      {/* Status badge */}
      <div className="flex justify-end mb-2">
        <span className={`text-xs px-1.5 py-0.5 rounded font-medium ${
          isFinal ? "bg-green-900 text-green-300"
          : game.status === "in_progress" ? "bg-yellow-900 text-yellow-300"
          : "bg-gray-700 text-gray-500"
        }`}>
          {isFinal ? "Final" : game.status === "in_progress" ? "Live" : "Scheduled"}
        </span>
      </div>

      {/* Away row */}
      <div className={`flex items-center gap-2 mb-1 ${game.predicted_winner === "away" ? "opacity-100" : "opacity-80"}`}>
        <TeamLogo teamId={game.away_team.team_id} abbr={game.away_team.abbreviation} />
        <span className={`text-sm font-semibold flex-1 ${awayWins ? "text-white" : "text-gray-300"}`}>
          {game.away_team.abbreviation}
        </span>
        {isFinal && (
          <span className={`text-lg font-bold tabular-nums ${awayWins ? "text-white" : "text-gray-500"}`}>
            {game.away_score}
          </span>
        )}
        {game.predicted_winner === "away" && !isFinal && (
          <span className="text-xs text-blue-400">▸</span>
        )}
      </div>

      {/* Home row */}
      <div className={`flex items-center gap-2 ${game.predicted_winner === "home" ? "opacity-100" : "opacity-80"}`}>
        <TeamLogo teamId={game.home_team.team_id} abbr={game.home_team.abbreviation} />
        <span className={`text-sm font-semibold flex-1 ${homeWins ? "text-white" : "text-gray-300"}`}>
          {game.home_team.abbreviation}
        </span>
        {isFinal && (
          <span className={`text-lg font-bold tabular-nums ${homeWins ? "text-white" : "text-gray-500"}`}>
            {game.home_score}
          </span>
        )}
        {game.predicted_winner === "home" && !isFinal && (
          <span className="text-xs text-blue-400">▸</span>
        )}
      </div>

      {/* Win probability bar */}
      {wp !== null && (
        <div className="mt-2.5">
          <div className="flex justify-between text-xs text-gray-500 mb-0.5">
            <span>{((1 - wp) * 100).toFixed(0)}%</span>
            <span>{(wp * 100).toFixed(0)}%</span>
          </div>
          <div className="h-1 bg-gray-600 rounded-full overflow-hidden flex">
            <div className="h-full bg-blue-500" style={{ width: `${(1 - wp) * 100}%` }} />
            <div className="h-full bg-orange-500" style={{ width: `${wp * 100}%` }} />
          </div>
        </div>
      )}
    </div>
  );
}

export default function GamesTab() {
  const [games, setGames] = useState<GameSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dateFrom, setDateFrom] = useState("2026-03-01");
  const [dateTo, setDateTo] = useState("2026-03-31");

  const loadGames = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchGames({ date_from: dateFrom, date_to: dateTo });
      setGames(data);
    } catch {
      setError("Failed to load games. Make sure the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { loadGames(); }, [dateFrom, dateTo]);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      // Convert YYYY-MM-DD to MM/DD/YYYY for NBA API
      const from = dateFrom.split("-").slice(1).concat(dateFrom.split("-")[0]).join("/").replace(/(\d+)\/(\d+)\/(\d+)/, "$1/$2/$3");
      const to = dateTo.split("-").slice(1).concat(dateTo.split("-")[0]).join("/").replace(/(\d+)\/(\d+)\/(\d+)/, "$1/$2/$3");
      await refreshGames(
        `${dateFrom.slice(5, 7)}/${dateFrom.slice(8, 10)}/${dateFrom.slice(0, 4)}`,
        `${dateTo.slice(5, 7)}/${dateTo.slice(8, 10)}/${dateTo.slice(0, 4)}`
      );
      await loadGames();
    } catch (e: any) {
      setError(`Refresh failed: ${e?.response?.data?.detail || e.message}`);
    } finally {
      setRefreshing(false);
    }
  };

  // Group games by date
  const gamesByDate = games.reduce<Record<string, GameSummary[]>>((acc, g) => {
    acc[g.game_date] = acc[g.game_date] || [];
    acc[g.game_date].push(g);
    return acc;
  }, {});

  return (
    <div>
      <div className="flex items-center gap-4 mb-6 flex-wrap">
        <h2 className="text-xl font-bold">Games</h2>
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-400">From</label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-sm"
          />
          <label className="text-sm text-gray-400">To</label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-sm"
          />
        </div>
        <button
          onClick={handleRefresh}
          disabled={refreshing}
          className="px-3 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 rounded text-sm font-medium transition-colors"
        >
          {refreshing ? "Fetching from NBA..." : "Refresh from NBA API"}
        </button>
      </div>

      {error && (
        <div className="bg-red-900/50 border border-red-700 rounded p-3 mb-4 text-sm text-red-300">
          {error}
        </div>
      )}

      {loading && (
        <div className="text-center text-gray-400 py-12">Loading games...</div>
      )}

      {!loading && games.length === 0 && (
        <div className="text-center text-gray-400 py-12">
          <p>No games found for this date range.</p>
          <p className="text-sm mt-1">Click "Refresh from NBA API" to fetch game data.</p>
        </div>
      )}

      {Object.entries(gamesByDate)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([date, dayGames]) => (
          <div key={date} className="mb-6">
            <h3 className="text-sm font-medium text-gray-400 mb-3">
              {new Date(date + "T12:00:00").toLocaleDateString("en-US", {
                weekday: "long", year: "numeric", month: "long", day: "numeric",
              })}
              <span className="ml-2 text-gray-600">({dayGames.length} games)</span>
            </h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-2">
              {dayGames.map((g) => (
                <GameCard key={g.game_id} game={g} />
              ))}
            </div>
          </div>
        ))}
    </div>
  );
}
