'use client';

import { useRef, useState } from 'react';
import type { PointerEvent } from 'react';
import { Bot, Grip, Loader2, MessageSquare, Send, X } from 'lucide-react';
import { sendAssistantMessage } from '@/lib/api';

type ChatMessage = {
  role: 'user' | 'assistant';
  content: string;
};

export function FloatingAssistant() {
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState({ right: 24, bottom: 24 });
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: 'assistant',
      content: '我是灵犀巡防 Security Operations Agent。可以研判告警、生成巡防报告，或先出规则草案并在你确认后写入。',
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const dragOffset = useRef<{ x: number; y: number } | null>(null);

  function beginDrag(event: PointerEvent<HTMLButtonElement | HTMLDivElement>) {
    dragOffset.current = {
      x: window.innerWidth - position.right - event.clientX,
      y: window.innerHeight - position.bottom - event.clientY,
    };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function onDrag(event: PointerEvent<HTMLButtonElement | HTMLDivElement>) {
    if (!dragOffset.current) return;
    const nextRight = window.innerWidth - event.clientX - dragOffset.current.x;
    const nextBottom = window.innerHeight - event.clientY - dragOffset.current.y;
    setPosition({
      right: Math.min(Math.max(nextRight, 12), window.innerWidth - 84),
      bottom: Math.min(Math.max(nextBottom, 12), window.innerHeight - 84),
    });
  }

  function endDrag(event: PointerEvent<HTMLButtonElement | HTMLDivElement>) {
    dragOffset.current = null;
    event.currentTarget.releasePointerCapture(event.pointerId);
  }

  async function send() {
    const text = input.trim();
    if (!text || loading) return;
    setMessages((prev) => [...prev, { role: 'user', content: text }]);
    setInput('');
    setLoading(true);
    try {
      const response = await sendAssistantMessage(text);
      setMessages((prev) => [...prev, { role: 'assistant', content: response.answer }]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: e instanceof Error ? `助手暂时不可用：${e.message}` : '助手暂时不可用，请稍后重试。' },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed z-[70]" style={{ right: position.right, bottom: position.bottom }}>
      {open ? (
        <div className="w-[360px] max-w-[calc(100vw-24px)] h-[520px] max-h-[calc(100vh-24px)] dashboard-card rounded-2xl border border-cyan-500/30 shadow-2xl shadow-cyan-950/40 flex flex-col overflow-hidden">
          <div
            className="px-4 py-3 border-b border-slate-700/50 flex items-center justify-between cursor-move bg-slate-900/80"
            onPointerDown={beginDrag}
            onPointerMove={onDrag}
            onPointerUp={endDrag}
          >
            <div className="flex items-center gap-2">
              <div className="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center">
                <Bot className="w-5 h-5 text-cyan-300" />
              </div>
              <div>
                <p className="text-sm font-semibold text-white">Security Operations Agent</p>
                <p className="text-xs text-slate-500">告警研判 · 规则配置 · 巡防报告</p>
              </div>
            </div>
            <button
              type="button"
              onPointerDown={(e) => e.stopPropagation()}
              onClick={(e) => {
                e.stopPropagation();
                setOpen(false);
              }}
              className="p-2 rounded-lg hover:bg-slate-700/60"
            >
              <X className="w-4 h-4 text-slate-400" />
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {messages.map((message, index) => (
              <div key={index} className={message.role === 'user' ? 'text-right' : 'text-left'}>
                <div className={`inline-block max-w-[88%] rounded-2xl px-3 py-2 text-sm leading-relaxed ${
                  message.role === 'user'
                    ? 'bg-cyan-500/20 text-cyan-50 border border-cyan-500/30'
                    : 'bg-slate-800/80 text-slate-100 border border-slate-700/60'
                }`}>
                  {message.content}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Loader2 className="w-4 h-4 animate-spin" />
                正在研判你的指令…
              </div>
            )}
          </div>
          <div className="p-3 border-t border-slate-700/50 bg-slate-900/70">
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    send();
                  }
                }}
                rows={2}
                placeholder="例如：研判告警 1"
                className="flex-1 resize-none rounded-xl bg-slate-800/80 border border-slate-700/60 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus:border-cyan-500/50"
              />
              <button type="button" onClick={send} disabled={!input.trim() || loading} className="p-3 rounded-xl bg-cyan-500 text-white disabled:opacity-50">
                <Send className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          onPointerDown={beginDrag}
          onPointerMove={onDrag}
          onPointerUp={endDrag}
          className="group w-16 h-16 rounded-2xl bg-gradient-to-br from-cyan-500 to-emerald-500 text-white shadow-xl shadow-cyan-950/40 border border-white/20 flex items-center justify-center"
          title="打开 Security Operations Agent，可拖动位置"
        >
          <MessageSquare className="w-7 h-7 group-hover:scale-110 transition-transform" />
          <Grip className="absolute -top-1 -right-1 w-5 h-5 text-cyan-100 bg-slate-900/80 rounded-full p-1" />
        </button>
      )}
    </div>
  );
}
