import client from "./client";
import type { GameSummary } from "../types";

export async function fetchGames(params?: {
  date_from?: string;
  date_to?: string;
  status?: string;
}): Promise<GameSummary[]> {
  const { data } = await client.get<GameSummary[]>("/games", { params });
  return data;
}

export async function refreshGames(
  dateFrom: string,
  dateTo: string
): Promise<{ new_games: number }> {
  const { data } = await client.post("/games/refresh", {
    date_from: dateFrom,
    date_to: dateTo,
  });
  return data;
}
