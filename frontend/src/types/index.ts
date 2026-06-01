// ---------------------------------------------------------------------------
// Shared types for the WCA frontend
// ---------------------------------------------------------------------------

/** A chat message in the UI. */
export interface UIMessage {
  id: string;
  role: 'user' | 'assistant' | 'tool';
  content: string;
  /** Summary of tool calls made in this message. */
  toolCalls?: string[];
  createdAt: string;
}

/** A document file attached to a session. */
export interface SessionFile {
  id: string;
  originalName: string;
  docType: 'docx' | 'xlsx' | 'pptx';
  sizeBytes: number;
  createdAt: string;
}

/** A conversation session. */
export interface Session {
  id: string;
  title: string;
  createdAt: string;
  updatedAt: string;
  fileCount: number;
  messageCount: number;
}

/** Toast notification. */
export interface Toast {
  id: string;
  type: 'success' | 'error' | 'info';
  message: string;
}
