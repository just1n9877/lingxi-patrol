'use client';

import { useState, useRef, useEffect } from 'react';
import {
  Send, Bot, User, Sparkles, Copy, ThumbsUp,
  ThumbsDown, Clock, AlertTriangle, Shield, Camera,
  Map, Lightbulb
} from 'lucide-react';
import { Sidebar, Header } from '@/components/Sidebar';
import { sendAssistantMessage } from '@/lib/api';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  likes?: number;
  suggestions?: string[];
  source?: string;
}

// 快捷问题
const quickQuestions = [
  { icon: AlertTriangle, text: '研判告警 1', color: 'amber' },
  { icon: Map, text: '东门晚上 10 点后有人进入就报警', color: 'purple' },
  { icon: Shield, text: '生成今日巡防日报', color: 'cyan' },
  { icon: Camera, text: '查看摄像头在线状态', color: 'emerald' },
];

const quickQuestionClasses: Record<string, { card: string; iconBox: string; icon: string }> = {
  amber: {
    card: 'hover:border-amber-500/50',
    iconBox: 'bg-amber-500/10 border-amber-500/20',
    icon: 'text-amber-400',
  },
  purple: {
    card: 'hover:border-purple-500/50',
    iconBox: 'bg-purple-500/10 border-purple-500/20',
    icon: 'text-purple-400',
  },
  cyan: {
    card: 'hover:border-cyan-500/50',
    iconBox: 'bg-cyan-500/10 border-cyan-500/20',
    icon: 'text-cyan-400',
  },
  emerald: {
    card: 'hover:border-emerald-500/50',
    iconBox: 'bg-emerald-500/10 border-emerald-500/20',
    icon: 'text-emerald-400',
  },
};

// 建议操作
const suggestedActions = [
  '生成今日巡防日报',
  '生成近 7 日周报',
  '检查设备运行状态',
  '创建规则草案',
];

const showAssistantSource = process.env.NEXT_PUBLIC_SHOW_ASSISTANT_SOURCE === 'true';

function sourceLabel(source?: string): string | null {
  if (!source || source === 'deepseek' || source === 'volcengine_doubao') return null;
  if (source === 'security_agent_action') return '已通过 Security Operations Agent 写入规则';
  if (source === 'security_agent_rule_draft') return '规则草案已生成，确认前不会写入数据库';
  if (source.includes('no_llm_key')) return '当前未检测到大模型密钥，已使用本地 Security Agent 回答';
  if (source.includes('llm_error')) return '大模型暂时不可用，已使用本地 Security Agent 回答';
  return null;
}

export default function AssistantPage() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: '1',
      role: 'assistant',
      content: '您好！我是灵犀巡防 Security Operations Agent，可以帮您：\n\n• 告警研判：解释高危程度、触发原因、证据和处置建议\n• 规则配置：先生成规则草案，确认后再写入数据库\n• 巡防报告：基于告警、摄像头状态和误报反馈生成日报/周报\n\n请直接下达安防任务。',
      timestamp: new Date(),
      suggestions: ['研判告警 1', '生成今日巡防日报', '东门晚上 10 点后有人进入就报警']
    }
  ]);
  const [inputValue, setInputValue] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const messageIdCounter = useRef(2);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const handleSend = async () => {
    if (!inputValue.trim()) return;

    const userMessage: Message = {
      id: `user-${messageIdCounter.current++}`,
      role: 'user',
      content: inputValue,
      timestamp: new Date()
    };

    setMessages(prev => [...prev, userMessage]);
    setInputValue('');
    setIsTyping(true);

    try {
      const response = await sendAssistantMessage(userMessage.content);
      const assistantMessage: Message = {
        id: `assistant-${messageIdCounter.current++}`,
        role: 'assistant',
        content: response.answer,
        timestamp: new Date(),
        suggestions: response.suggestions,
        source: response.source,
      };
      setMessages(prev => [...prev, assistantMessage]);
    } catch (e) {
      setMessages(prev => [...prev, {
        id: `assistant-${messageIdCounter.current++}`,
        role: 'assistant',
        content: e instanceof Error ? `助手接口调用失败：${e.message}` : '助手接口调用失败',
        timestamp: new Date(),
        suggestions: ['重新登录', '查看系统状态', '稍后重试'],
      }]);
    } finally {
      setIsTyping(false);
    }
  };

  const handleSuggestionClick = (suggestion: string) => {
    setInputValue(suggestion);
    inputRef.current?.focus();
  };

  const handleQuickQuestion = (question: string) => {
    setInputValue(question);
    setTimeout(() => handleSend(), 100);
  };

  return (
    <Sidebar currentPath="/assistant">
      <Header 
        title="灵犀巡防 · Security Operations Agent" 
        subtitle="告警研判、规则配置确认流、巡防日报/周报"
        statusBadge={
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-cyan-500/10 border border-cyan-500/30">
            <Bot className="w-4 h-4 text-cyan-400" />
            <span className="text-cyan-400 text-sm font-medium">Agent 在线</span>
          </div>
        }
      />

      <div className="flex-1 flex flex-col overflow-hidden">
        {/* 消息区域 */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {messages.map((message) => (
            <div 
              key={message.id} 
              className={`flex gap-4 ${message.role === 'user' ? 'flex-row-reverse' : ''}`}
            >
              {/* 头像 */}
              <div className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${
                message.role === 'assistant' 
                  ? 'bg-gradient-to-br from-cyan-500/20 to-emerald-500/20 border border-cyan-500/30' 
                  : 'bg-gradient-to-br from-purple-500/20 to-pink-500/20 border border-purple-500/30'
              }`}>
                {message.role === 'assistant' ? (
                  <Bot className="w-5 h-5 text-cyan-400" />
                ) : (
                  <User className="w-5 h-5 text-purple-400" />
                )}
              </div>

              {/* 消息内容 */}
              <div className={`max-w-[70%] ${message.role === 'user' ? 'text-right' : ''}`}>
                <div className={`inline-block p-4 rounded-2xl ${
                  message.role === 'assistant'
                    ? 'bg-slate-800/80 border border-slate-700/50 rounded-tl-sm'
                    : 'bg-cyan-500/20 border border-cyan-500/30 rounded-tr-sm'
                }`}>
                  <p className="text-white whitespace-pre-line text-sm leading-relaxed">
                    {message.content}
                  </p>
                </div>

                {/* 时间 */}
                <div className={`flex items-center gap-2 mt-1 text-xs text-slate-500 ${
                  message.role === 'user' ? 'justify-end' : ''
                }`}>
                  <Clock className="w-3 h-3" />
                  <span>{message.timestamp.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</span>
                  {(showAssistantSource && message.source) && <span>来源：{message.source}</span>}
                </div>
                {message.role === 'assistant' && sourceLabel(message.source) && (
                  <div className="mt-2 text-xs text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2 py-1 inline-block">
                    {sourceLabel(message.source)}
                  </div>
                )}

                {/* 建议操作 */}
                {message.suggestions && message.role === 'assistant' && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    {message.suggestions.map((suggestion, index) => (
                      <button
                        key={index}
                        onClick={() => handleSuggestionClick(suggestion)}
                        className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800/50 text-slate-300 border border-slate-700/50 hover:border-cyan-500/50 hover:text-cyan-400 transition-colors"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                )}

                {/* 点赞/踩 */}
                {message.role === 'assistant' && (
                  <div className="flex items-center gap-2 mt-2">
                    <button className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs text-slate-500 hover:text-emerald-400 hover:bg-emerald-500/10 transition-colors">
                      <ThumbsUp className="w-3 h-3" />
                    </button>
                    <button className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs text-slate-500 hover:text-red-400 hover:bg-red-500/10 transition-colors">
                      <ThumbsDown className="w-3 h-3" />
                    </button>
                    <button className="flex items-center gap-1 px-2 py-1 rounded-lg text-xs text-slate-500 hover:text-cyan-400 hover:bg-cyan-500/10 transition-colors">
                      <Copy className="w-3 h-3" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}

          {/* 正在输入指示器 */}
          {isTyping && (
            <div className="flex gap-4">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-500/20 to-emerald-500/20 border border-cyan-500/30 flex items-center justify-center">
                <Bot className="w-5 h-5 text-cyan-400" />
              </div>
              <div className="bg-slate-800/80 border border-slate-700/50 rounded-2xl rounded-tl-sm p-4">
                <div className="flex items-center gap-2">
                  <div className="flex gap-1">
                    <span className="w-2 h-2 rounded-full bg-cyan-400 animate-bounce" style={{ animationDelay: '0ms' }} />
                    <span className="w-2 h-2 rounded-full bg-cyan-400 animate-bounce" style={{ animationDelay: '150ms' }} />
                    <span className="w-2 h-2 rounded-full bg-cyan-400 animate-bounce" style={{ animationDelay: '300ms' }} />
                  </div>
                  <span className="text-sm text-slate-400">Agent 正在研判...</span>
                </div>
              </div>
            </div>
          )}

          {/* 快捷问题（当没有消息或只有欢迎消息时显示） */}
          {messages.length === 1 && (
            <div className="mt-8">
              <p className="text-sm text-slate-500 mb-4 flex items-center gap-2">
                <Lightbulb className="w-4 h-4" />
                试试这样问我：
              </p>
              <div className="grid grid-cols-2 gap-3">
                {quickQuestions.map((question, index) => {
                  const classes = quickQuestionClasses[question.color] ?? quickQuestionClasses.cyan;
                  return (
                    <button
                      key={index}
                      onClick={() => handleQuickQuestion(question.text)}
                      className={`p-4 rounded-xl bg-slate-800/50 border border-slate-700/50 ${classes.card} transition-all group text-left`}
                    >
                      <div className="flex items-center gap-3">
                        <div className={`w-10 h-10 rounded-lg ${classes.iconBox} border flex items-center justify-center group-hover:scale-110 transition-transform`}>
                          <question.icon className={`w-5 h-5 ${classes.icon}`} />
                        </div>
                        <span className="text-sm text-slate-300 group-hover:text-white transition-colors">{question.text}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* 输入区域 */}
        <div className="p-4 border-t border-slate-700/30 bg-slate-900/50">
          <div className="max-w-4xl mx-auto">
            <div className="relative">
              <textarea
                ref={inputRef}
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="输入您的问题，按Enter发送..."
                className="w-full px-4 py-3 pr-24 rounded-xl bg-slate-800/50 border border-slate-700/50 text-white text-sm placeholder:text-slate-500 focus:outline-none focus:border-cyan-500/50 transition-colors resize-none"
                rows={1}
              />
              <div className="absolute right-2 bottom-2 flex items-center gap-2">
                <button className="p-2 rounded-lg hover:bg-slate-700/50 transition-colors">
                  <Sparkles className="w-5 h-5 text-cyan-400" />
                </button>
                <button 
                  onClick={handleSend}
                  disabled={!inputValue.trim()}
                  className="p-2 rounded-lg bg-cyan-500 text-white hover:bg-cyan-400 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Send className="w-5 h-5" />
                </button>
              </div>
            </div>
            <div className="flex items-center justify-between mt-3">
              <div className="flex items-center gap-4">
                {suggestedActions.slice(0, 3).map((action, index) => (
                  <button
                    key={index}
                    onClick={() => handleSuggestionClick(action)}
                    className="text-xs text-slate-500 hover:text-cyan-400 transition-colors"
                  >
                    {action}
                  </button>
                ))}
              </div>
              <span className="text-xs text-slate-600">按 Enter 发送 · Shift+Enter 换行</span>
            </div>
          </div>
        </div>
      </div>
    </Sidebar>
  );
}
