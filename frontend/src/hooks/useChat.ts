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

interface SSEFrame {
  event: string;
  data: string;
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

  /**
   * Parse SSE stream into { event, data } frames.
   * SSE format:
   *   event: <name>\n
   *   data: <payload>\n
   *   \n
   */
  function* parseSSE(buffer: string): Generator<SSEFrame> {
    const frames = buffer.split(/\n\n/);
    for (const frame of frames) {
      if (!frame.trim()) continue;
      let event = 'message';
      let data = '';
      for (const line of frame.split('\n')) {
        if (line.startsWith('event: ')) event = line.slice(7).trim();
        else if (line.startsWith('data: ')) data = line.slice(6);
      }
      if (data) yield { event, data };
    }
  }

  const send = useCallback(async (text: string) => {
    if (!text.trim() || isStreaming || !sessionId) return;

    const userMsg: UIMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: text,
      createdAt: new Date().toISOString(),
    };
    const assistantId = crypto.randomUUID();

    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: assistantId, role: 'assistant', content: '', toolCalls: [], createdAt: new Date().toISOString() },
    ]);
    setIsStreaming(true);

    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const response = await fetch(`/api/chat/${sessionId}/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text }),
        signal: controller.signal,
      });

      if (!response.ok) throw new Error(`HTTP ${response.status}`);

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let sseBuffer = '';
      const toolCallsAcc: string[] = [];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        sseBuffer += decoder.decode(value, { stream: true });

        // Process complete SSE frames (separated by double newline)
        for (const { event, data: rawData } of parseSSE(sseBuffer)) {
          // Mark the buffer as consumed up to the last complete frame
          // (parseSSE is a generator, we process frames one at a time)

          if (event === 'text') {
            try {
              const parsed = JSON.parse(rawData);
              if (parsed.text) {
                setMessages((prev) =>
                  prev.map((m) =>
                    m.id === assistantId
                      ? { ...m, content: m.content + parsed.text }
                      : m,
                  ),
                );
              }
            } catch { /* skip malformed */ }
          } else if (event === 'tool_call') {
            try {
              const parsed = JSON.parse(rawData);
              const cmds: string[] = parsed.commands || [];
              if (cmds.length > 0) {
                for (const cmd of cmds) {
                  toolCallsAcc.push(`🔧 ${cmd}`);
                }
              } else {
                toolCallsAcc.push(`🔧 工具调用 (${parsed.count || '?'} 次)`);
              }
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, toolCalls: [...toolCallsAcc] }
                    : m,
                ),
              );
            } catch { /* skip */ }
          } else if (event === 'error') {
            try {
              const parsed = JSON.parse(rawData);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantId
                    ? { ...m, content: m.content + `\n\n❌ ${parsed.error || '未知错误'}` }
                    : m,
                ),
              );
            } catch { /* skip */ }
          }
          // event: done — silently consumed
        }

        // Reset buffer to contain only incomplete data (after last \n\n)
        const lastDoubleNewline = sseBuffer.lastIndexOf('\n\n');
        sseBuffer = lastDoubleNewline >= 0 ? sseBuffer.slice(lastDoubleNewline + 2) : sseBuffer;
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name === 'AbortError') return;
      const errorMsg = err instanceof Error ? err.message : 'Unknown error';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? { ...m, content: m.content || `❌ 连接中断: ${errorMsg}` }
            : m,
        ),
      );
    } finally {
      setIsStreaming(false);
      abortRef.current = null;
    }
  }, [sessionId, isStreaming]);

  return { messages, isStreaming, send, clear, loadHistory };
}
