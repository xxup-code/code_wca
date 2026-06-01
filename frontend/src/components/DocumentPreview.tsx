// ---------------------------------------------------------------------------
// DocumentPreview — iframe-based Office document preview via OfficeCLI watch
// ---------------------------------------------------------------------------

import React, { useState } from 'react';

interface Props {
  sessionId: string;
  fileId: string | null;
  fileName: string | null;
}

const DocumentPreview: React.FC<Props> = ({ sessionId, fileId, fileName }) => {
  const [loading, setLoading] = useState(true);

  if (!fileId) {
    return (
      <div className="preview-empty">
        <div className="preview-empty-icon">📄</div>
        <p>选择左侧文件列表中的文档来预览</p>
      </div>
    );
  }

  const previewUrl = `/api/files/${sessionId}/preview/${fileId}`;

  return (
    <div className="preview-container">
      <div className="preview-header">
        <span className="preview-title">{fileName || 'Document Preview'}</span>
        <a
          className="preview-popout"
          href={previewUrl}
          target="_blank"
          rel="noopener noreferrer"
          title="在新标签页中打开"
        >
          ↗
        </a>
      </div>
      {loading && (
        <div className="preview-loading">
          <span>⏳ 正在启动 OfficeCLI 预览服务…</span>
        </div>
      )}
      <iframe
        className="preview-iframe"
        src={previewUrl}
        onLoad={() => setLoading(false)}
        title="Document Preview"
        sandbox="allow-scripts allow-same-origin"
      />
    </div>
  );
};

export default DocumentPreview;
