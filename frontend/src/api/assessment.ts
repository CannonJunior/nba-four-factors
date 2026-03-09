import client from "./client";
import type {
  AssessmentMetrics,
  ResidualPoint,
  FactorWeights,
  AppConfig,
} from "../types";

export async function fetchMetrics(params?: {
  date_from?: string;
  date_to?: string;
  rolling_n?: number;
}): Promise<AssessmentMetrics> {
  const { data } = await client.get<AssessmentMetrics>("/assessment/metrics", { params });
  return data;
}

export async function fetchResiduals(params?: {
  date_from?: string;
  date_to?: string;
}): Promise<ResidualPoint[]> {
  const { data } = await client.get<ResidualPoint[]>("/assessment/residuals", { params });
  return data;
}

export async function updateWeights(weights: FactorWeights): Promise<void> {
  await client.put("/assessment/weights", { weights });
}

export async function optimizeWeights(): Promise<{
  optimal_weights: FactorWeights;
  best_brier_score: number;
  iterations_evaluated: number;
}> {
  const { data } = await client.post("/assessment/optimize");
  return data;
}

export async function fetchConfig(): Promise<AppConfig> {
  const { data } = await client.get<AppConfig>("/config");
  return data;
}

export async function updateConfig(updates: Partial<AppConfig>): Promise<AppConfig> {
  const { data } = await client.put<AppConfig>("/config", updates);
  return data;
}
