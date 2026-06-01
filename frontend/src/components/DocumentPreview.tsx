// ---------------------------------------------------------------------------
// DocumentPreview — OfficeCLI watch preview via iframe
// ---------------------------------------------------------------------------

import React, { useState, useEffect } from 'react';

interface Props {
  sessionId: string;
  fileId: string | null;
  fileName: string | null;
}

const DocumentPreview: React.FC<Props> = ({ sessionId, fileId, fileName }) => {
  const [watchUrl, setWatchUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!fileId || !sessionId) {
      setWatchUrl(null);
      setError(null);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    fetch(`/api/files/${sessionId}/preview/${fileId}`)
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data: { url: string }) => {
        if (!cancelled) {
          setWatchUrl(data.url);
          setLoading(false);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) {
          setError(err.message);
          setLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, [fileId, sessionId]);

  if (!fileId) {
    return (
      <div className="preview-empty">
        <div className="preview-empty-icon">📄</div>
        <p>选择左侧文件列表中的文档来预览</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="preview-empty">
        <div className="preview-empty-icon">⚠️</div>
        <p>无法启动预览</p>
        <p className="chat-empty-hint">{error}</p>
      </div>
    );
  }

  if (loading || !watchUrl) {
    return (
      <div className="preview-loading">
        <span className="file-uploading-spinner" />
        <span>正在启动 OfficeCLI 预览...</span>
      </div>
    );
  }

  return (
    <div className="preview-container">
      <div className="preview-header">
        <span className="preview-title">{fileName || 'Preview'}</span>
        <a
          className="preview-popout"
          href={watchUrl}
          target="_blank"
          rel="noopener noreferrer"
          title="在新标签页中打开"
        >
          ↗
        </a>
      </div>
      <iframe
        className="preview-iframe"
        src={watchUrl}
        title="Document Preview"
      />
    </div>
  );
};

export default DocumentPreview;
