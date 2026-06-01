// ---------------------------------------------------------------------------
// Chat — message list + ChatInput, the main conversation panel
// ---------------------------------------------------------------------------

import React from 'react';
import type { UIMessage } from '../types';
import ChatInput from './ChatInput';

interface Props {
  messages: UIMessage[];
  isStreaming: boolean;
  onSend: (text: string) => void;
}

/** Simple Markdown-like renderer for assistant messages. */
function renderContent(text: string): string {
  // Escape HTML
  let html = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  // Code blocks ```
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g,
    '<pre><code class="language-$1">$2</code></pre>');
  // Inline code `
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  // Bold **
  html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  // Italic *
  html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
  // Newlines
  html = html.replace(/\n/g, '<br/>');

  return html;
}

const Chat: React.FC<Props> = ({ messages, isStreaming, onSend }) => {
  return (
    <div className="chat-container">
      <div className="chat-messages">
        {messages.length === 0 && (
          <div className="chat-empty">
            <div className="chat-empty-icon">📄🤖</div>
            <p>上传一份 Office 文档，然后告诉我想怎么修改它</p>
            <p className="chat-empty-hint">例如：「把第一段翻译成英文」「在表格第三行后加一行」「把第三页的图表样式改成蓝色」</p>
          </div>
        )}
        {messages.map((msg) => (
          <div key={msg.id} className={`chat-message chat-message--${msg.role}`}>
            <div className="chat-message-avatar">
              {msg.role === 'user' ? '👤' : msg.role === 'tool' ? '🔧' : '🤖'}
            </div>
            <div className="chat-message-body">
              <div
                className="chat-message-content"
                dangerouslySetInnerHTML={{
                  __html: msg.role === 'user' ? msg.content : renderContent(msg.content),
                }}
              />
              {msg.role === 'assistant' && !msg.content && isStreaming && (
                <span className="chat-loading-dots">思考中<span>.</span><span>.</span><span>.</span></span>
              )}
            </div>
          </div>
        ))}
      </div>
      <ChatInput onSend={onSend} disabled={isStreaming} />
    </div>
  );
};

export default Chat;
