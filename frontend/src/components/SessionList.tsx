// ---------------------------------------------------------------------------
// SessionList — sidebar listing conversation sessions with create/delete
// ---------------------------------------------------------------------------

import React, { useState, useEffect } from 'react';
import type { Session } from '../types';

interface Props {
  activeId: string | null;
  onSelect: (session: Session) => void;
  onNew: () => void;
}

const SessionList: React.FC<Props> = ({ activeId, onSelect, onNew }) => {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchSessions = async () => {
    try {
      const res = await fetch('/api/sessions');
      if (res.ok) {
        const data: Session[] = await res.json();
        setSessions(data);
      }
    } catch {
      // Backend not available
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSessions();
    // Poll every 5 seconds for updates
    const interval = setInterval(fetchSessions, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await fetch(`/api/sessions/${id}`, { method: 'DELETE' });
      setSessions((prev) => prev.filter((s) => s.id !== id));
    } catch {
      // ignore
    }
  };

  const handleCreate = async () => {
    try {
      const res = await fetch('/api/sessions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: 'New Session' }),
      });
      if (res.ok) {
        const s: Session = await res.json();
        setSessions((prev) => [s, ...prev]);
        onSelect(s);
        return;  // onSelect already activates; don't call onNew to avoid clearing
      }
    } catch {
      // ignore
    }
    onNew();
  };

  const formatDate = (iso: string) => {
    const d = new Date(iso);
    return d.toLocaleString('zh-CN', {
      month: '2-digit', day: '2-digit',
      hour: '2-digit', minute: '2-digit',
    });
  };

  return (
    <div className="session-sidebar">
      <button className="session-new-btn" onClick={handleCreate}>
        ＋ 新建会话
      </button>
      <div className="session-list">
        {loading && <div className="session-loading">加载中…</div>}
        {!loading && sessions.length === 0 && (
          <div className="session-empty">暂无会话</div>
        )}
        {sessions.map((s) => (
          <div
            key={s.id}
            className={`session-item ${s.id === activeId ? 'session-item--active' : ''}`}
            onClick={() => onSelect(s)}
          >
            <div className="session-item-title">{s.title || 'Untitled'}</div>
            <div className="session-item-meta">
              <span>{formatDate(s.updatedAt)}</span>
              <span>💬{s.messageCount}</span>
              <span>📄{s.fileCount}</span>
            </div>
            <button
              className="session-delete-btn"
              onClick={(e) => handleDelete(s.id, e)}
              title="删除会话"
            >
              ✕
            </button>
          </div>
        ))}
      </div>
    </div>
  );
};

export default SessionList;
