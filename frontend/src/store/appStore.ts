import { create } from "zustand";
import type { TabName, AppConfig, FactorWeights } from "../types";

interface AppState {
  currentTab: TabName;
  selectedGameId: string | null;
  config: AppConfig | null;
  weights: FactorWeights;

  setTab: (tab: TabName) => void;
  selectGame: (gameId: string) => void;
  setConfig: (config: AppConfig) => void;
  setWeights: (weights: FactorWeights) => void;
}

export const useAppStore = create<AppState>((set) => ({
  currentTab: "games",
  selectedGameId: null,
  config: null,
  weights: { efg: 0.4, tov: 0.25, orb: 0.2, ftr: 0.15 },

  setTab: (tab) => set({ currentTab: tab }),
  selectGame: (gameId) => set({ selectedGameId: gameId, currentTab: "game_detail" }),
  setConfig: (config) =>
    set({
      config,
      weights: {
        efg: config.weight_efg,
        tov: config.weight_tov,
        orb: config.weight_orb,
        ftr: config.weight_ftr,
      },
    }),
  setWeights: (weights) => set({ weights }),
}));
