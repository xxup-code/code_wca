// ---------------------------------------------------------------------------
// Chat — message list + ChatInput, the main conversation panel
// ---------------------------------------------------------------------------

import React, { useEffect, useRef } from 'react';
import type { UIMessage } from '../types';
import ChatInput from './ChatInput';

interface Props {
  messages: UIMessage[];
  isStreaming: boolean;
  onSend: (text: string) => void;
}

/** Lightweight Markdown-like → HTML converter. */
function renderContent(text: string): string {
  let html = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Code blocks: ```lang\n...\n```
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
  // Inline code: `...`
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  // Bold: **...**
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  // Newlines → <br>
  html = html.replace(/\n/g, '<br/>');

  return html;
}

/** Auto-scroll to bottom when new messages arrive. */
function useAutoScroll(deps: unknown[]) {
  const bottomRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return bottomRef;
}

const Chat: React.FC<Props> = ({ messages, isStreaming, onSend }) => {
  const bottomRef = useAutoScroll([messages]);

  return (
    <div className="chat-container">
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <div className="chat-empty-icon">📄🤖</div>
            <p>上传 Office 文档，用自然语言编辑</p>
            <p className="chat-empty-hint">
              例如：「把第一段翻译成英文」「C列求和」「把第三页图表样式改成蓝色」
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`chat-message chat-message--${msg.role}`}>
            <div className="chat-message-avatar">
              {msg.role === 'user' ? '👤' : msg.role === 'tool' ? '🔧' : '🤖'}
            </div>
            <div className="chat-message-body">
              {/* Tool call indicators */}
              {msg.toolCalls && msg.toolCalls.length > 0 && (
                <div className="chat-tool-calls">
                  {msg.toolCalls.map((tc, i) => (
                    <div key={i} className="chat-tool-call-tag">{tc}</div>
                  ))}
                </div>
              )}

              {/* Message content */}
              {msg.content && (
                <div
                  className="chat-message-content"
                  dangerouslySetInnerHTML={{
                    __html: msg.role === 'user'
                      ? msg.content.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                      : renderContent(msg.content),
                  }}
                />
              )}

              {/* Thinking indicator — streaming but no content yet */}
              {msg.role === 'assistant' && !msg.content && !msg.toolCalls?.length && isStreaming && (
                <div className="chat-thinking">
                  <span className="chat-thinking-dot" />
                  <span className="chat-thinking-dot" />
                  <span className="chat-thinking-dot" />
                  <span className="chat-thinking-label">思考中...</span>
                </div>
              )}
            </div>
          </div>
        ))}

        <div ref={bottomRef} />
      </div>

      <ChatInput onSend={onSend} disabled={isStreaming} />
    </div>
  );
};

export default Chat;
