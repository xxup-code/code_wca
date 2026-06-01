// ---------------------------------------------------------------------------
// FileUpload — drag-and-drop file upload for Office documents
// ---------------------------------------------------------------------------

import React, { useState, useRef, useCallback } from 'react';
import type { SessionFile } from '../types';
import { toast } from './Toast';

interface Props {
  sessionId: string;
  files: SessionFile[];
  onFilesChange: (files: SessionFile[]) => void;
  onPreviewFile: (fileId: string) => void;
  activePreviewId: string | null;
}

const ACCEPTED_TYPES = ['.docx', '.doc', '.xlsx', '.xls', '.pptx', '.ppt', '.csv'];

const ICONS: Record<string, string> = {
  docx: '📝', xlsx: '📊', pptx: '📽',
};

const FileUpload: React.FC<Props> = ({
  sessionId, files, onFilesChange, onPreviewFile, activePreviewId,
}) => {
  const [uploading, setUploading] = useState<string[]>([]); // filenames being uploaded
  const [dragOver, setDragOver] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const fetchFiles = useCallback(async () => {
    if (!sessionId) return;
    try {
      const res = await fetch(`/api/files/${sessionId}/list`);
      if (res.ok) {
        const data: SessionFile[] = await res.json();
        onFilesChange(data);
      }
    } catch {
      // backend unreachable — silent
    }
  }, [sessionId, onFilesChange]);

  const uploadOne = async (file: File) => {
    const ext = file.name.split('.').pop()?.toLowerCase();
    const valid = ACCEPTED_TYPES.some((t) => t.endsWith(ext || ''));
    if (!valid) {
      toast.error(`不支持 .${ext}，支持: ${ACCEPTED_TYPES.join(', ')}`);
      return;
    }

    setUploading((prev) => [...prev, file.name]);
    setError(null);

    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(`/api/files/${sessionId}/upload`, { method: 'POST', body: form });
      if (res.ok) {
        toast.success(`${file.name} 上传成功`);
        await fetchFiles();
      } else {
        const err = await res.json().catch(() => ({ detail: '未知错误' }));
        toast.error(`上传失败: ${err.detail}`);
      }
    } catch {
      toast.error(`上传失败: 网络错误`);
    } finally {
      setUploading((prev) => prev.filter((n) => n !== file.name));
    }
  };

  const handleFiles = (fileList: FileList) => {
    // Batch upload — process sequentially to avoid server overload
    const files = Array.from(fileList);
    (async () => {
      for (const f of files) {
        await uploadOne(f);
      }
    })();
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    handleFiles(e.dataTransfer.files);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      handleFiles(e.target.files);
      e.target.value = ''; // allow re-upload same file
    }
  };

  const handleDelete = async (fileId: string) => {
    try {
      const res = await fetch(`/api/files/${sessionId}/${fileId}`, { method: 'DELETE' });
      if (res.ok) {
        await fetchFiles();
        toast.info('文件已删除');
      }
    } catch {
      toast.error('删除失败');
    }
  };

  const isBusy = uploading.length > 0;

  return (
    <div className="file-upload-area">
      <div
        className={`file-drop-zone${dragOver ? ' file-drop-zone--active' : ''}${isBusy ? ' file-drop-zone--busy' : ''}`}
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
          {isBusy
            ? `⏳ 正在上传 (${uploading.length} 个文件)...`
            : '📁 拖拽文件 或 点击上传'}
        </span>
        <span className="file-drop-hint">支持 .docx .xlsx .pptx .csv</span>
      </div>

      {error && <div className="file-upload-error">{error}</div>}

      {uploading.length > 0 && (
        <div className="file-uploading-list">
          {uploading.map((name) => (
            <div key={name} className="file-uploading-item">
              <span className="file-uploading-spinner" />
              {name}
            </div>
          ))}
        </div>
      )}

      {files.length > 0 && (
        <div className="file-list">
          {files.map((f) => (
            <div
              key={f.id}
              className={`file-item${activePreviewId === f.id ? ' file-item--active' : ''}`}
            >
              <span
                className="file-item-name"
                onClick={() => onPreviewFile(f.id)}
                title={f.originalName}
              >
                <span className="file-item-icon">{ICONS[f.docType] || '📄'}</span>
                <span className="file-item-text">{f.originalName}</span>
              </span>
              <span className="file-item-size">{(f.sizeBytes / 1024).toFixed(1)} KB</span>
              <button
                className="file-delete-btn"
                onClick={(e) => { e.stopPropagation(); handleDelete(f.id); }}
                title="删除文件"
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
