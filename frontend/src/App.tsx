// ---------------------------------------------------------------------------
// App — root layout: sidebar (sessions + files) | chat | document preview
// ---------------------------------------------------------------------------

import React, { useState, useEffect, useCallback } from 'react';
import type { Session, SessionFile, UIMessage } from './types/index';
import SessionList from './components/SessionList';
import FileUpload from './components/FileUpload';
import Chat from './components/Chat';
import DocumentPreview from './components/DocumentPreview';
import ToastContainer from './components/Toast';
import { useChat } from './hooks/useChat';

const App: React.FC = () => {
  const [activeSession, setActiveSession] = useState<Session | null>(null);
  const [sessionFiles, setSessionFiles] = useState<SessionFile[]>([]);
  const [previewFileId, setPreviewFileId] = useState<string | null>(null);

  const sessionId = activeSession?.id || '';

  const { messages, isStreaming, send, loadHistory } = useChat({ sessionId });

  // Load messages and files when session changes
  useEffect(() => {
    if (!activeSession) {
      loadHistory([]);
      setSessionFiles([]);
      setPreviewFileId(null);
      return;
    }

    setPreviewFileId(null);

    fetch(`/api/sessions/${activeSession.id}/messages`)
      .then((res) => res.ok ? res.json() : [])
      .then((msgs: UIMessage[]) => loadHistory(msgs))
      .catch(() => {});

    fetch(`/api/files/${activeSession.id}/list`)
      .then((res) => res.ok ? res.json() : [])
      .then((files: SessionFile[]) => setSessionFiles(files))
      .catch(() => {});
  }, [activeSession?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleSessionSelect = useCallback((s: Session) => {
    setActiveSession(s);
  }, []);

  const handleNewSession = useCallback(() => {
    setActiveSession(null);
  }, []);

  const handlePreviewFile = useCallback((fileId: string) => {
    setPreviewFileId((prev) => (prev === fileId ? null : fileId));
  }, []);

  const handleClosePreview = useCallback(() => {
    setPreviewFileId(null);
  }, []);

  const previewFileName = previewFileId
    ? sessionFiles.find((f) => f.id === previewFileId)?.originalName || null
    : null;

  return (
    <div className="app-layout">
      {/* Toast notifications */}
      <ToastContainer />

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

      {/* Main chat area */}
      <main className="main-area">
        {activeSession ? (
          <Chat messages={messages} isStreaming={isStreaming} onSend={send} />
        ) : (
          <div className="welcome-screen">
            <div className="welcome-icon">👋</div>
            <h2>欢迎使用 Web Office Agent</h2>
            <p>新建或选择一个会话，上传 Office 文档开始编辑</p>
          </div>
        )}
      </main>

      {/* Preview panel */}
      {previewFileId && activeSession && (
        <aside className="preview-panel">
          <button className="preview-close-btn" onClick={handleClosePreview} title="关闭预览">
            ✕
          </button>
          <DocumentPreview
            sessionId={activeSession.id}
            fileId={previewFileId}
            fileName={previewFileName}
          />
        </aside>
      )}
    </div>
  );
};

export default App;
