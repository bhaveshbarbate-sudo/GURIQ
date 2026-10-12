"use client";

import { Button } from "@/components/ui/button";
import { chatWithNova, regenerateNova } from "@/lib/api";
import { ChatResponse, Message as MessageType } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Send, Sparkles, Copy, RotateCcw, X } from "lucide-react";
import { useEffect, useRef, useState, useCallback } from "react";
import DOMPurify from "dompurify";

interface NovaChatProps {
  className?: string;
  initialMessages?: MessageType[];
  conversationId?: number | null;
  onConversationCreated?: (conversationId: string) => void;
  placeholder?: string;
}

export function NovaChat({
  className,
  initialMessages = [],
  conversationId,
  onConversationCreated,
  placeholder = "Ask Nova anything…",
}: NovaChatProps) {
  const [messages, setMessages] = useState<MessageType[]>(initialMessages);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isRegenerating, setIsRegenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(
    conversationId ? String(conversationId) : null
  );
  const scrollRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, isLoading, scrollToBottom]);

  useEffect(() => {
    if (conversationId) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setCurrentConversationId(String(conversationId));
    }
  }, [conversationId]);

  // Cleanup in-flight requests on unmount
  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || isLoading) return;

    const userMessage: MessageType = {
      id: crypto.randomUUID(),
      role: "user",
      content: text,
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setError(null);
    setIsLoading(true);

    // Abort any in-flight request before starting a new one
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const response: ChatResponse = await chatWithNova({
        message: text,
        conversation_id: currentConversationId || undefined,
      }, controller.signal);

      // Update conversation ID if this was a new conversation
      if (!currentConversationId && response.conversation_id) {
        setCurrentConversationId(response.conversation_id);
        onConversationCreated?.(response.conversation_id);
      }

      const novaMessage: MessageType = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: response.reply,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, novaMessage]);
    } catch (err) {
      // Ignore abort errors - they're expected when user stops/generates new message
      if (err instanceof DOMException && err.name === 'AbortError') {
        return;
      }
      setError(err instanceof Error ? err.message : "Nova is unavailable right now.");
    } finally {
      setIsLoading(false);
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  const copyToClipboard = async (content: string) => {
    await navigator.clipboard.writeText(content);
  };

  /**
   * Safely format markdown content with proper HTML sanitization.
   * Uses dompurify to prevent XSS while allowing basic markdown formatting.
   */
  const formatMessage = (content: string) => {
    // Apply markdown formatting, then sanitize to prevent XSS.
    // DOMPurify handles HTML escaping internally, so we skip manual
    // HTML escaping here — doing so would cause double-escaped output
    // like &lt;strong&gt; instead of bold formatting.
    let formatted = content
      .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.*?)\*/g, "<em>$1</em>")
      .replace(/`(.*?)`/g, "<code>$1</code>")
      .replace(/\n/g, "<br />");

    return DOMPurify.sanitize(formatted, {
      ALLOWED_TAGS: ['strong', 'em', 'code', 'br'],
      ALLOWED_ATTR: []
    });
  };

  return (
    <div className={cn("flex flex-col h-full bg-mist", className)}>
      <div className="flex-1 flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm mx-auto w-full max-w-3xl">
        <div
          ref={scrollRef}
          className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-5"
        >
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center py-10 text-center">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
                <Sparkles size={22} />
              </div>
              <p className="text-sm font-medium text-slate-900">Nova is here to help</p>
              <p className="max-w-xs text-xs text-slate-500">
                Ask about your career, today&apos;s focus, or anything you&apos;re working toward.
              </p>
            </div>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              className={cn("flex w-full gap-3", message.role === "user" ? "justify-end" : "justify-start")}
            >
              {message.role === "assistant" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-cyan-500 text-white shadow-sm">
                  <Sparkles size={16} />
                </div>
              )}
              <div
                className={cn(
                  "group max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[75%]",
                  message.role === "user"
                    ? "bg-emerald-600 text-white rounded-br-md"
                    : "bg-slate-100 text-slate-800 rounded-bl-md"
                )}
              >
                <div
                  className="prose prose-sm max-w-none"
                  dangerouslySetInnerHTML={{ __html: formatMessage(message.content) }}
                />
                <div className="flex items-center justify-end gap-1 mt-2 opacity-0 group-hover:opacity-100">
                  {message.role === "assistant" && (
                    <>
                      <button
                        onClick={() => copyToClipboard(message.content)}
                        className="p-1 rounded text-slate-400 hover:text-slate-600 hover:bg-slate-200 transition-colors"
                        aria-label="Copy message"
                        title="Copy"
                      >
                        <Copy size={12} />
                      </button>
                      <button
                        onClick={async () => {
                          if (!currentConversationId || isLoading || isRegenerating) return;
                          setIsRegenerating(true);
                          try {
                            const response = await regenerateNova({
                              conversation_id: parseInt(currentConversationId, 10),
                            });
                            setMessages(prev => {
                              const newMessages = [...prev];
                              for (let i = newMessages.length - 1; i >= 0; i--) {
                                if (newMessages[i].role === "assistant") {
                                  newMessages[i] = {
                                    ...newMessages[i],
                                    content: response.reply,
                                  };
                                  break;
                                }
                              }
                              return newMessages;
                            });
                            if (response.conversation_id) {
                              setCurrentConversationId(String(response.conversation_id));
                            }
                          } catch (err) {
                            setError(err instanceof Error ? err.message : "Failed to regenerate.");
                          } finally {
                            setIsRegenerating(false);
                          }
                        }}
                        className="p-1 rounded text-slate-400 hover:text-slate-600 hover:bg-slate-200 transition-colors"
                        aria-label="Regenerate response"
                        title="Regenerate Nova&apos;s last response"
                      >
                        <RotateCcw size={12} />
                      </button>
                    </>
                  )}
                </div>
              </div>
              {message.role === "user" && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-600">
                  <span className="text-xs font-medium">
                    {message.content.slice(0, 1).toUpperCase()}
                  </span>
                </div>
              )}
            </div>
          ))}

          {isLoading && (
            <div className="flex justify-start">
              <div className="flex items-center gap-2 rounded-2xl rounded-bl-md bg-slate-100 px-4 py-3 text-sm text-slate-600 group">
                <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.3s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.15s]" />
                <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500" />
                <button
                  onClick={() => {
                    abortControllerRef.current?.abort();
                    setIsLoading(false);
                  }}
                  className="ml-2 p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                  aria-label="Stop generating"
                  title="Stop"
                >
                  <X size={14} />
                </button>
              </div>
            </div>
          )}

          {error && (
            <div className="flex justify-center">
              <div className="flex items-center gap-2 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">
                <span>{error}</span>
                <button
                  onClick={() => setError(null)}
                  className="p-1 rounded text-rose-400 hover:text-rose-600 hover:bg-rose-100"
                  aria-label="Dismiss error"
                >
                  <X size={14} />
                </button>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        <form onSubmit={handleSubmit} className="border-t border-slate-100 p-3 sm:p-4">
          <div className="flex items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder={placeholder}
              className="flex-1 min-h-[44px] max-h-32 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-guriq focus:outline-none focus:ring-4 focus:ring-guriq/15 resize-none"
              rows={1}
              disabled={isLoading}
            />
            <Button
              type="submit"
              isLoading={isLoading}
              disabled={!input.trim() || isLoading}
              leftIcon={<Send size={16} />}
              className="h-10"
            >
              Send
            </Button>
          </div>
          <p className="mt-2 text-xs text-slate-400 text-center">
            Press Enter to send, Shift+Enter for new line
          </p>
        </form>
      </div>
    </div>
  );
}
