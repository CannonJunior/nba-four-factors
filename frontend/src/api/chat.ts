import client from "./client";

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export async function sendChatMessage(
  message: string,
  gameId?: string | null
): Promise<string> {
  const { data } = await client.post<{ reply: string }>("/chat/message", {
    message,
    game_id: gameId ?? null,
  });
  return data.reply;
}

/**
 * Open an SSE stream for chat. Calls onChunk with each text chunk,
 * onDone when the stream closes, and onError on failure.
 * Returns a cleanup function that aborts the request.
 */
export function streamChatMessage(
  message: string,
  gameId: string | null,
  onChunk: (chunk: string) => void,
  onDone: () => void,
  onError: (err: string) => void
): () => void {
  const params = new URLSearchParams({ message });
  if (gameId) params.set("game_id", gameId);
  const url = `/api/chat/stream?${params.toString()}`;

  const controller = new AbortController();

  fetch(url, { signal: controller.signal })
    .then(async (res) => {
      if (!res.ok) {
        onError(`Server error: ${res.status}`);
        return;
      }
      const reader = res.body?.getReader();
      if (!reader) { onError("No response body"); return; }
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          if (line.startsWith("data: ")) {
            const payload = line.slice(6).trim();
            if (payload === "[DONE]") { onDone(); return; }
            if (payload) {
              try {
                // Chunks are JSON-encoded to safely carry embedded newlines
                onChunk(JSON.parse(payload));
              } catch {
                onChunk(payload); // fallback for plain-text frames
              }
            }
          }
        }
      }
      onDone();
    })
    .catch((err) => {
      if (err.name !== "AbortError") onError(err.message ?? "Stream error");
    });

  return () => controller.abort();
}
