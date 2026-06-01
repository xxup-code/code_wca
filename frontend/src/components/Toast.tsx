// ---------------------------------------------------------------------------
// Toast — lightweight notification stack
// ---------------------------------------------------------------------------

import React, { useEffect, useState, useCallback } from 'react';
import type { Toast as ToastType } from '../types';

// Simple global event emitter for toasts
type ToastListener = (toast: ToastType) => void;
const listeners = new Set<ToastListener>();

let _id = 0;
function nextId() {
  return `toast_${++_id}_${Date.now()}`;
}

export const toast = {
  success(msg: string) { emit({ id: nextId(), type: 'success', message: msg }); },
  error(msg: string) { emit({ id: nextId(), type: 'error', message: msg }); },
  info(msg: string) { emit({ id: nextId(), type: 'info', message: msg }); },
};

function emit(t: ToastType) {
  listeners.forEach((fn) => fn(t));
}

export function useToastListener() {
  const [toasts, setToasts] = useState<ToastType[]>([]);

  useEffect(() => {
    const handler = (t: ToastType) => {
      setToasts((prev) => [...prev, t]);
      // Auto-dismiss after 4 seconds
      setTimeout(() => {
        setToasts((prev) => prev.filter((x) => x.id !== t.id));
      }, 4000);
    };
    listeners.add(handler);
    return () => { listeners.delete(handler); };
  }, []);

  return toasts;
}

const ToastContainer: React.FC = () => {
  const toasts = useToastListener();

  return (
    <div className="toast-container">
      {toasts.map((t) => (
        <div key={t.id} className={`toast toast--${t.type}`}>
          <span className="toast-icon">
            {t.type === 'success' ? '✓' : t.type === 'error' ? '✕' : 'ℹ'}
          </span>
          <span className="toast-message">{t.message}</span>
        </div>
      ))}
    </div>
  );
};

export default ToastContainer;
