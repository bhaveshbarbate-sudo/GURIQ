"use client";

import { Button } from "@/components/ui/button";
import { chatWithNova } from "@/lib/api";
import { ChatResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Send, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface Message {
  id: string;
  role: "user" | "nova";
  content: string;
  created_at?: string;
}

interface NovaChatProps {
  className?: string;
  initialMessages?: Message[];
  placeholder?: string;
}

export function NovaChat({
  className,
  initialMessages = [],
  placeholder = "Ask Nova anything…",
}: NovaChatProps) {
  const [messages, setMessages] = useState<Message[]>(initialMessages);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, isLoading]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || isLoading) return;

    const userMessage: Message = { id: crypto.randomUUID(), role: "user", content: text };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setError(null);
    setIsLoading(true);

    try {
      const response: ChatResponse = await chatWithNova({ message: text });
      const novaMessage: Message = {
        id: crypto.randomUUID(),
        role: "nova",
        content: response.reply,
        created_at: response.created_at,
      };
      setMessages((prev) => [...prev, novaMessage]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Nova is unavailable right now.");
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <div className={cn("flex flex-col rounded-2xl border border-white/60 bg-white/80 shadow-sm backdrop-blur-sm", className)}>
      <div
        ref={scrollRef}
        className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-5"
        style={{ maxHeight: "min(60vh, 520px)" }}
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
            className={cn("flex w-full", message.role === "user" ? "justify-end" : "justify-start")}
          >
            <div
              className={cn(
                "max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[75%]",
                message.role === "user"
                  ? "bg-emerald-600 text-white rounded-br-md"
                  : "bg-slate-100 text-slate-800 rounded-bl-md"
              )}
            >
              {message.content}
            </div>
          </div>
        ))}

        {isLoading && (
          <div className="flex justify-start">
            <div className="flex items-center gap-2 rounded-2xl rounded-bl-md bg-slate-100 px-4 py-3 text-sm text-slate-600">
              <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.3s]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500 [animation-delay:-0.15s]" />
              <span className="h-2 w-2 animate-bounce rounded-full bg-emerald-500" />
            </div>
          </div>
        )}

        {error && <p className="text-center text-xs text-rose-600">{error}</p>}
      </div>

      <form onSubmit={handleSubmit} className="border-t border-slate-100 p-3 sm:p-4">
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={placeholder}
            className="flex-1 rounded-xl border border-slate-200 bg-white/70 px-4 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-emerald-400 focus:outline-none focus:ring-4 focus:ring-emerald-500/15"
          />
          <Button type="submit" isLoading={isLoading} disabled={!input.trim()} leftIcon={<Send size={16} />}>
            Send
          </Button>
        </div>
      </form>
    </div>
  );
}
