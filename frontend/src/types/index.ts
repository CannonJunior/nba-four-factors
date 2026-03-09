// TypeScript types mirroring backend Pydantic schemas

export interface Team {
  id: number;
  team_id: number;
  abbreviation: string;
  full_name: string;
  conference: string | null;
  division: string | null;
}

export interface GameSummary {
  game_id: string;
  game_date: string; // YYYY-MM-DD
  home_team: Team;
  away_team: Team;
  status: "scheduled" | "in_progress" | "final";
  home_score: number | null;
  away_score: number | null;
  season: string;
  predicted_winner: "home" | "away" | null;
  win_probability_home: number | null;
}

export interface FourFactors {
  efg_pct: number | null;
  tov_pct: number | null;
  orb_pct: number | null;
  ftr: number | null;
  composite: number | null;
}

export interface FactorWeights {
  efg: number;
  tov: number;
  orb: number;
  ftr: number;
}

export interface TeamPrediction {
  factors: FourFactors;
  raw_factors: FourFactors;
  composite: number | null;
  players_included: number;
  total_expected_minutes: number;
  minutes_coverage_pct: number;
  used_fallback: boolean;
}

export interface GamePrediction {
  game_id: string;
  game_date: string;
  home_team: Team;
  away_team: Team;
  game_status: string;
  home: TeamPrediction;
  away: TeamPrediction;
  win_probability_home: number;
  predicted_winner: "home" | "away";
  weights: FactorWeights;
  rolling_n: number;
  predicted_at: string;
  staleness_warning: boolean;
}

export interface PlayerFactors {
  player_id: number;
  player_db_id: number;
  full_name: string;
  position: string | null;
  is_available: boolean;
  override_minutes: number | null;
  expected_minutes: number | null;
  factors: FourFactors | null;
  games_used: number | null;
}

export interface RosterResponse {
  game_id: string;
  home_team: Team;
  away_team: Team;
  home_players: PlayerFactors[];
  away_players: PlayerFactors[];
  rolling_n: number;
}

export interface GameActuals {
  game_id: string;
  home: FourFactors;
  away: FourFactors;
  actual_winner: "home" | "away" | null;
  computed_at: string;
}

export interface FactorErrorMetrics {
  mae: number;
  rmse: number;
  bias: number;
}

export interface CalibrationBin {
  bin_low: number;
  bin_high: number;
  predicted_rate: number;
  actual_rate: number;
  count: number;
}

export interface AssessmentMetrics {
  games_evaluated: number;
  date_range_start: string;
  date_range_end: string;
  rolling_n: number;
  win_accuracy: number;
  brier_score: number;
  log_loss: number;
  per_factor: Record<string, FactorErrorMetrics>;
  composite_pearson_r: number | null;
  calibration: CalibrationBin[];
}

export interface ResidualPoint {
  game_id: string;
  game_date: string;
  home_team_abbr: string;
  away_team_abbr: string;
  predicted_composite_diff: number;
  actual_point_diff: number;
  predicted_winner: string;
  actual_winner: string;
  correct: boolean;
}

export interface AppConfig {
  rolling_n: number;
  weight_efg: number;
  weight_tov: number;
  weight_orb: number;
  weight_ftr: number;
  logistic_k: number;
  home_advantage: number;
  def_blend_ratio: number;
  ollama_model: string;
  nba_season: string;
}

export type TabName = "games" | "game_detail" | "assessment" | "chat";
