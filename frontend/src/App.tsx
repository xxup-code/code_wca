// ---------------------------------------------------------------------------
// App — root layout: sidebar (sessions + files) | chat | document preview
// ---------------------------------------------------------------------------

import React, { useState, useEffect, useCallback } from 'react';
import type { Session, SessionFile, UIMessage } from './types/index';
import SessionList from './components/SessionList';
import FileUpload from './components/FileUpload';
import Chat from './components/Chat';
import DocumentPreview from './components/DocumentPreview';
import { useChat } from './hooks/useChat';

const App: React.FC = () => {
  const [activeSession, setActiveSession] = useState<Session | null>(null);
  const [sessionFiles, setSessionFiles] = useState<SessionFile[]>([]);
  const [previewFileId, setPreviewFileId] = useState<string | null>(null);

  const sessionId = activeSession?.id || '';

  const { messages, isStreaming, send, loadHistory } = useChat({
    sessionId,
  });

  // When a session is selected, load its messages and files
  useEffect(() => {
    if (!activeSession) return;
    setPreviewFileId(null);

    fetch(`/api/sessions/${activeSession.id}/messages`)
      .then((res) => res.json())
      .then((msgs: UIMessage[]) => loadHistory(msgs))
      .catch(() => {});

    fetch(`/api/files/${activeSession.id}/list`)
      .then((res) => res.json())
      .then((files: SessionFile[]) => setSessionFiles(files))
      .catch(() => {});
  }, [activeSession?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSessionSelect = useCallback((s: Session) => {
    setActiveSession(s);
  }, []);

  const handleNewSession = useCallback(() => {
    setActiveSession(null);
    setSessionFiles([]);
    setPreviewFileId(null);
  }, []);

  const handlePreviewFile = useCallback((fileId: string) => {
    setPreviewFileId((prev) => (prev === fileId ? null : fileId));
  }, []);

  const previewFileName = previewFileId
    ? sessionFiles.find((f) => f.id === previewFileId)?.originalName || null
    : null;

  return (
    <div className="app-layout">
      {/* Sidebar */}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <h1>📄 WCA</h1>
          <span className="sidebar-subtitle">Web Office Agent</span>
        </div>
        <SessionList
          activeId={activeSession?.id || null}
          onSelect={handleSessionSelect}
          onNew={handleNewSession}
        />
        {activeSession && (
          <FileUpload
            sessionId={activeSession.id}
            files={sessionFiles}
            onFilesChange={setSessionFiles}
            onPreviewFile={handlePreviewFile}
            activePreviewId={previewFileId}
          />
        )}
      </aside>

      {/* Main */}
      <main className="main-area">
        {activeSession ? (
          <Chat
            messages={messages}
            isStreaming={isStreaming}
            onSend={send}
          />
        ) : (
          <div className="chat-empty">
            <div className="chat-empty-icon">👋</div>
            <p>选择一个会话或新建会话开始</p>
          </div>
        )}
      </main>

      {/* Preview panel (shown when a file is selected for preview) */}
      {previewFileId && (
        <aside className="preview-panel">
          <DocumentPreview
            sessionId={sessionId}
            fileId={previewFileId}
            fileName={previewFileName}
          />
        </aside>
      )}
    </div>
  );
};

export default App;
