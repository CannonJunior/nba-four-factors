import { useState, useEffect, useRef } from "react";
import { fetchGames } from "../../api/games";
import { streamChatMessage } from "../../api/chat";
import type { GameSummary } from "../../types";

interface Message {
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
}

function MessageBubble({ msg }: { msg: Message }) {
  const isUser = msg.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"} mb-3`}>
      <div
        className={`max-w-[80%] rounded-lg px-4 py-2.5 text-sm whitespace-pre-wrap ${
          isUser
            ? "bg-blue-600 text-white"
            : "bg-gray-700 text-gray-100"
        }`}
      >
        {msg.content}
        {msg.streaming && (
          <span className="inline-block w-1.5 h-3.5 bg-gray-400 ml-0.5 animate-pulse rounded-sm" />
        )}
      </div>
    </div>
  );
}

export default function ChatTab() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [selectedGameId, setSelectedGameId] = useState<string | null>(null);
  const [games, setGames] = useState<GameSummary[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const abortRef = useRef<(() => void) | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Load recent games for the context selector (last 30 days of March 2026)
  useEffect(() => {
    fetchGames({ date_from: "2026-03-01", date_to: "2026-03-31" })
      .then(setGames)
      .catch(() => {});
  }, []);

  // Auto-scroll to bottom when messages update
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = () => {
    const text = input.trim();
    if (!text || streaming) return;

    setError(null);
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: text }]);

    // Add a placeholder assistant message
    setMessages((prev) => [
      ...prev,
      { role: "assistant", content: "", streaming: true },
    ]);
    setStreaming(true);

    const abort = streamChatMessage(
      text,
      selectedGameId,
      // onChunk: append to the last assistant message
      (chunk) => {
        setMessages((prev) => {
          const updated = [...prev];
          const last = updated[updated.length - 1];
          if (last.role === "assistant") {
            updated[updated.length - 1] = {
              ...last,
              content: last.content + chunk,
            };
          }
          return updated;
        });
      },
      // onDone
      () => {
        setStreaming(false);
        abortRef.current = null;
        setMessages((prev) => {
          const updated = [...prev];
          const last = updated[updated.length - 1];
          if (last.role === "assistant") {
            updated[updated.length - 1] = { ...last, streaming: false };
          }
          return updated;
        });
      },
      // onError
      (err) => {
        setStreaming(false);
        abortRef.current = null;
        setError(`Chat error: ${err}`);
        setMessages((prev) => {
          const updated = [...prev];
          const last = updated[updated.length - 1];
          if (last.role === "assistant" && last.content === "") {
            return updated.slice(0, -1); // Remove empty placeholder
          }
          if (last.role === "assistant") {
            updated[updated.length - 1] = { ...last, streaming: false };
          }
          return updated;
        });
      }
    );

    abortRef.current = abort;
    textareaRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const handleStop = () => {
    abortRef.current?.();
    abortRef.current = null;
    setStreaming(false);
    setMessages((prev) => {
      const updated = [...prev];
      const last = updated[updated.length - 1];
      if (last.role === "assistant") {
        updated[updated.length - 1] = { ...last, streaming: false };
      }
      return updated;
    });
  };

  const handleClear = () => {
    if (streaming) handleStop();
    setMessages([]);
    setError(null);
  };

  const selectedGame = games.find((g) => g.game_id === selectedGameId);

  return (
    <div className="max-w-4xl flex flex-col" style={{ height: "calc(100vh - 160px)" }}>
      <div className="flex items-center gap-4 mb-4 flex-wrap">
        <h2 className="text-xl font-bold">AI Chat</h2>

        {/* Game context selector */}
        <div className="flex items-center gap-2">
          <label className="text-sm text-gray-400">Game context:</label>
          <select
            value={selectedGameId ?? ""}
            onChange={(e) => setSelectedGameId(e.target.value || null)}
            className="bg-gray-800 border border-gray-600 rounded px-2 py-1 text-sm text-gray-200 max-w-xs"
          >
            <option value="">General (no game context)</option>
            {games.map((g) => (
              <option key={g.game_id} value={g.game_id}>
                {g.game_date} — {g.away_team.abbreviation} @ {g.home_team.abbreviation}
                {g.status === "final" ? " (Final)" : ""}
              </option>
            ))}
          </select>
        </div>

        <button
          onClick={handleClear}
          className="ml-auto text-xs text-gray-500 hover:text-gray-300 transition-colors"
        >
          Clear chat
        </button>
      </div>

      {selectedGame && (
        <div className="bg-gray-800 rounded px-3 py-2 mb-3 text-xs text-gray-400">
          Context: <strong className="text-gray-200">
            {selectedGame.away_team.abbreviation} @ {selectedGame.home_team.abbreviation}
          </strong>{" "}
          ({selectedGame.game_date})
          {selectedGame.status === "final" && selectedGame.home_score !== null && (
            <> — Final: {selectedGame.away_score}–{selectedGame.home_score}</>
          )}
        </div>
      )}

      {error && (
        <div className="bg-red-900/50 border border-red-700 rounded p-2 mb-3 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Message history */}
      <div className="flex-1 overflow-y-auto bg-gray-900 rounded-lg p-4 mb-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-600 py-16 text-sm">
            <p className="text-2xl mb-3">🏀</p>
            <p>Ask me anything about NBA Four Factors predictions.</p>
            <p className="mt-1">Select a game above to get game-specific context.</p>
            <div className="mt-4 text-left max-w-sm mx-auto space-y-1 text-gray-700">
              <p>Try: "Which team had the best eFG% this month?"</p>
              <p>Try: "Explain the Four Factors model."</p>
              <p>Try: "How confident are we in today's predictions?"</p>
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <MessageBubble key={i} msg={msg} />
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input area */}
      <div className="flex gap-2 items-end">
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={streaming}
          placeholder="Ask a question… (Enter to send, Shift+Enter for newline)"
          rows={2}
          className="flex-1 bg-gray-800 border border-gray-600 rounded-lg px-3 py-2 text-sm text-gray-100 placeholder-gray-600 resize-none focus:outline-none focus:border-blue-500 disabled:opacity-50"
        />
        {streaming ? (
          <button
            onClick={handleStop}
            className="px-4 py-2 bg-red-700 hover:bg-red-600 rounded-lg text-sm font-medium transition-colors"
          >
            Stop
          </button>
        ) : (
          <button
            onClick={sendMessage}
            disabled={!input.trim()}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-40 rounded-lg text-sm font-medium transition-colors"
          >
            Send
          </button>
        )}
      </div>
    </div>
  );
}
