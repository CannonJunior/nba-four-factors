import client from "./client";
import type { GamePrediction, GameActuals, RosterResponse } from "../types";

export async function fetchPrediction(
  gameId: string,
  params?: { rolling_n?: number }
): Promise<GamePrediction> {
  const { data } = await client.get<GamePrediction>(`/predictions/${gameId}`, { params });
  return data;
}

export async function recalculatePrediction(
  gameId: string,
  rollingN?: number
): Promise<GamePrediction> {
  const { data } = await client.post<GamePrediction>(
    `/predictions/${gameId}/recalculate`,
    null,
    { params: { rolling_n: rollingN } }
  );
  return data;
}

export async function fetchActuals(gameId: string): Promise<GameActuals> {
  const { data } = await client.get<GameActuals>(`/predictions/${gameId}/actuals`);
  return data;
}

export async function fetchRoster(
  gameId: string,
  rollingN?: number
): Promise<RosterResponse> {
  const { data } = await client.get<RosterResponse>(`/games/${gameId}/roster`, {
    params: { rolling_n: rollingN },
  });
  return data;
}

export async function updatePlayerAvailability(
  gameId: string,
  playerDbId: number,
  isAvailable: boolean,
  overrideMinutes: number | null
): Promise<void> {
  await client.put(`/games/${gameId}/players/${playerDbId}/availability`, {
    is_available: isAvailable,
    override_minutes: overrideMinutes,
    source: "manual",
  });
}
