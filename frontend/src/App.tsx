import { useEffect } from "react";
import { useAppStore } from "./store/appStore";
import { fetchConfig } from "./api/assessment";
import GamesTab from "./components/games/GamesTab";
import GameDetailTab from "./components/game_detail/GameDetailTab";
import AssessmentTab from "./components/assessment/AssessmentTab";
import ChatTab from "./components/chat/ChatTab";
import type { TabName } from "./types";

const TABS: { id: TabName; label: string }[] = [
  { id: "games", label: "Games" },
  { id: "game_detail", label: "Game Detail" },
  { id: "assessment", label: "Assessment" },
  { id: "chat", label: "AI Chat" },
];

export default function App() {
  const { currentTab, setTab, setConfig } = useAppStore();

  useEffect(() => {
    fetchConfig()
      .then(setConfig)
      .catch(() => console.warn("Could not load config"));
  }, []);

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100">
      {/* Header */}
      <header className="bg-gray-900 border-b border-gray-700 px-6 py-3 flex items-center gap-4">
        <div className="flex items-center gap-2">
          <span className="text-2xl">🏀</span>
          <h1 className="text-xl font-bold text-white">NBA Four Factors</h1>
          <span className="text-xs text-gray-500 ml-1">2025-26</span>
        </div>
      </header>

      {/* Tab bar */}
      <nav className="bg-gray-900 border-b border-gray-700 px-6">
        <div className="flex gap-1">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setTab(tab.id)}
              className={`px-4 py-3 text-sm font-medium transition-colors ${
                currentTab === tab.id
                  ? "text-blue-400 border-b-2 border-blue-400"
                  : "text-gray-400 hover:text-gray-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </nav>

      {/* Tab content */}
      <main className="p-6">
        {currentTab === "games" && <GamesTab />}
        {currentTab === "game_detail" && <GameDetailTab />}
        {currentTab === "assessment" && <AssessmentTab />}
        {currentTab === "chat" && <ChatTab />}
      </main>
    </div>
  );
}
