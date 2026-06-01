// ---------------------------------------------------------------------------
// useChat — manages SSE streaming chat with the WCA backend
// ---------------------------------------------------------------------------

import { useState, useCallback, useRef } from 'react';
import type { UIMessage } from '../types';

interface UseChatOptions {
  sessionId: string;
}

interface UseChatReturn {
  messages: UIMessage[];
  isStreaming: boolean;
  send: (text: string) => Promise<void>;
  clear: () => void;
  loadHistory: (msgs: UIMessage[]) => void;
}

export function useChat({ sessionId }: UseChatOptions): UseChatReturn {
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const clear = useCallback(() => {
    setMessages([]);
  }, []);

  const loadHistory = useCallback((msgs: UIMessage[]) => {
    setMessages(msgs);
  }, []);

  const send = useCallback(async (text: string) => {
    if (!text.trim() || isStreaming) return;

    // Add user message immediately
    const userMsg: UIMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
      createdAt: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMsg]);
    setIsStreaming(true);

    // Prepare for streaming
    const controller = new AbortController();
    abortRef.current = controller;

    // Placeholder for assistant's streaming response
    const assistantId = crypto.randomUUID();
    setMessages((prev) => [
      ...prev,
      { id: assistantId, role: 'assistant', content: '', createdAt: new Date().toISOString() },
    ]);

    try {
      const response = await fetch(`/api/chat/${sessionId}/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
        signal: controller.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        // Keep the last possibly-incomplete line in the buffer
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('event: text')) continue; // skip event label, data is on next line
          if (line.startsWith('event: ')) continue; // skip other event labels

          if (line.startsWith('data: ')) {
            const dataStr = line.slice(6);
            try {
              const data = JSON.parse(dataStr);
              if (data.text) {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId
                      ? { ...m, content: m.content + data.text }
                      : m,
                  ),
                );
              }
            } catch {
              // Non-JSON data — skip
            }
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name === 'AbortError') return;
      const errorMsg = err instanceof Error ? err.message : 'Unknown error';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId ? { ...m, content: `Error: ${errorMsg}` } : m,
        ),
      );
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
    }
  }, [sessionId, isStreaming]);

  return { messages, isStreaming, send, clear, loadHistory };
}
