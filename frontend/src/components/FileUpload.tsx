// ---------------------------------------------------------------------------
// FileUpload — drag-and-drop file upload for Office documents
// ---------------------------------------------------------------------------

import React, { useState, useRef, useCallback } from 'react';
import type { SessionFile } from '../types';

interface Props {
  sessionId: string;
  files: SessionFile[];
  onFilesChange: (files: SessionFile[]) => void;
  onPreviewFile: (fileId: string) => void;
  activePreviewId: string | null;
}

const ACCEPTED_TYPES = [
  '.docx', '.doc',
  '.xlsx', '.xls',
  '.pptx', '.ppt',
  '.csv',
];

const FileUpload: React.FC<Props> = ({
  sessionId, files, onFilesChange, onPreviewFile, activePreviewId,
}) => {
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchFiles = useCallback(async () => {
    try {
      const res = await fetch(`/api/files/${sessionId}/list`);
      if (res.ok) {
        const data: SessionFile[] = await res.json();
        onFilesChange(data);
      }
    } catch {
      // ignore
    }
  }, [sessionId, onFilesChange]);

  const uploadFile = async (file: File) => {
    const ext = file.name.split('.').pop()?.toLowerCase();
    const valid = ACCEPTED_TYPES.some((t) => t.endsWith(ext || ''));
    if (!valid) {
      alert(`不支持的文件类型: .${ext}。支持: ${ACCEPTED_TYPES.join(', ')}`);
      return;
    }

    setUploading(true);
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(`/api/files/${sessionId}/upload`, {
        method: 'POST',
        body: form,
      });
      if (res.ok) {
        await fetchFiles();
      } else {
        const err = await res.json();
        alert(`上传失败: ${err.detail || '未知错误'}`);
      }
    } catch {
      alert('上传失败: 网络错误');
    } finally {
      setUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    for (const file of Array.from(e.dataTransfer.files)) {
      uploadFile(file);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      for (const file of Array.from(e.target.files)) {
        uploadFile(file);
      }
      e.target.value = ''; // reset so same file can be re-uploaded
    }
  };

  const handleDelete = async (fileId: string) => {
    try {
      await fetch(`/api/files/${sessionId}/${fileId}`, { method: 'DELETE' });
      await fetchFiles();
    } catch {
      // ignore
    }
  };

  const iconFor = (docType: string) => {
    switch (docType) {
      case 'docx': return '📝';
      case 'xlsx': return '📊';
      case 'pptx': return '📽️';
      default: return '📄';
    }
  };

  return (
    <div className="file-upload-area">
      <div
        className={`file-drop-zone ${dragOver ? 'file-drop-zone--active' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_TYPES.join(',')}
          onChange={handleFileChange}
          style={{ display: 'none' }}
          multiple
        />
        <span className="file-drop-label">
          {uploading ? '⏳ 上传中…' : '📁 拖拽文件到此处 或 点击上传'}
        </span>
      </div>

      {files.length > 0 && (
        <div className="file-list">
          {files.map((f) => (
            <div
              key={f.id}
              className={`file-item ${activePreviewId === f.id ? 'file-item--active' : ''}`}
            >
              <span
                className="file-item-name"
                onClick={() => onPreviewFile(f.id)}
              >
                {iconFor(f.docType)} {f.originalName}
              </span>
              <span className="file-item-size">
                {(f.sizeBytes / 1024).toFixed(1)} KB
              </span>
              <button
                className="file-delete-btn"
                onClick={() => handleDelete(f.id)}
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default FileUpload;
