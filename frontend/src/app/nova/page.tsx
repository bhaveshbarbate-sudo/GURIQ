"use client";

import { NovaChat } from "@/components/nova-chat";
import { NovaSidebar } from "@/components/nova-sidebar";
import { ProtectedRoute } from "@/components/protected-route";
import { getAIHealth, getConversations, getConversation, deleteConversation, updateConversationTitle } from "@/lib/api";
import { AIHealthResponse, Conversation, ConversationDetail, Message } from "@/lib/types";
import { RefreshCw, Menu, Sparkles, Lightbulb, BookOpen, Target, MessageSquare, Map, ListTodo, BarChart3, Trophy, ArrowRight, Sparkles as SparklesIcon, Activity } from "lucide-react";
import { NovaMascot } from "@/components/nova-mascot";
import { useEffect, useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import Link from "next/link";
import { Button } from "@/components/ui/button";

export default function NovaPage() {
  return (
    <ProtectedRoute>
      <Nova />
    </ProtectedRoute>
  );
}
function Nova() {
  const [health, setHealth] = useState<AIHealthResponse | null>(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);
  const [activeConversation, setActiveConversation] = useState<ConversationDetail | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [creatingConversation, setCreatingConversation] = useState(false);

  // Load AI health
  const loadHealth = useCallback(async () => {
    setHealthLoading(true);
    try {
      const data = await getAIHealth();
      setHealth(data);
    } catch {
      setHealth(null);
    } finally {
      setHealthLoading(false);
    }
  }, []);

  // Load conversations
  const loadConversations = useCallback(async () => {
    setConversationsLoading(true);
    try {
      const data = await getConversations();
      setConversations(data);
    } catch (err) {
      console.error("Failed to load conversations:", err);
      setConversations([]);
    } finally {
      setConversationsLoading(false);
    }
  }, []);

  // Load a specific conversation with messages
  const loadConversation = useCallback(async (conversationId: number) => {
    try {
      const data = await getConversation(conversationId);
      setActiveConversation(data);
      setActiveConversationId(conversationId);
      setSidebarOpen(false); // Close sidebar on mobile after selection
    } catch (err) {
      console.error("Failed to load conversation:", err);
    }
  }, []);

  // Handle new conversation creation
  const handleNewConversation = useCallback(() => {
    setActiveConversationId(null);
    setActiveConversation(null);
    setSidebarOpen(false);
  }, []);

  // Handle conversation created from chat
  const handleConversationCreated = useCallback((conversationId: string) => {
    const id = parseInt(conversationId, 10);
    if (!isNaN(id)) {
      loadConversation(id);
    }
  }, [loadConversation]);

  // Handle conversation deletion
  const handleDeleteConversation = useCallback(async (conversationId: number) => {
    try {
      await deleteConversation(conversationId);
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConversationId === conversationId) {
        handleNewConversation();
      }
    } catch (err) {
      console.error("Failed to delete conversation:", err);
    }
  }, [activeConversationId, handleNewConversation]);

  // Handle conversation rename
  const handleRenameConversation = useCallback(async (conversationId: number, title: string) => {
    try {
      await updateConversationTitle(conversationId, title);
      setConversations((prev) =>
        prev.map((c) => (c.id === conversationId ? { ...c, title } : c))
      );
      if (activeConversation?.id === conversationId) {
        setActiveConversation((prev) => (prev ? { ...prev, title } : null));
      }
    } catch (err) {
      console.error("Failed to rename conversation:", err);
    }
  }, [activeConversation]);

  // Initial load
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadHealth();
    loadConversations();
  }, [loadHealth, loadConversations]);

  // Auto-generate title from first user message
  useEffect(() => {
    if (activeConversation && !activeConversation.title && activeConversation.messages.length > 0) {
      const firstUserMessage = activeConversation.messages.find((m) => m.role === "user");
      if (firstUserMessage) {
        const title = firstUserMessage.content.slice(0, 50) + (firstUserMessage.content.length > 50 ? "..." : "");
        updateConversationTitle(activeConversation.id, title).catch(console.error);
        // Updating conversation title from first user message is a side-effect triggered by message changes.
        // This is intentional behavior, not a "setState in effect" anti-pattern.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setConversations((prev) =>
          prev.map((c) => (c.id === activeConversation.id ? { ...c, title } : c))
        );
        setActiveConversation((prev) => (prev ? { ...prev, title } : null));
      }
    }
  }, [activeConversation]);

  // Quick actions for common Nova interactions
  const quickActions = [
    { icon: SparklesIcon, label: "Plan my week", prompt: "Help me plan my week based on my current roadmap and goals." },
    { icon: Lightbulb, label: "Explain a concept", prompt: "Explain a concept I'm struggling with in simple terms." },
    { icon: BookOpen, label: "Learning resources", prompt: "Recommend learning resources for my current skill focus." },
    { icon: Target, label: "Break down a goal", prompt: "Help me break down my current goal into smaller, actionable steps." },
  ];

  return (
    <div className="flex h-full min-h-[calc(100vh-4rem)] bg-background">
      {/* Mobile sidebar overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left sidebar column: conversation list */}
      <aside
        className={cn(
          "fixed lg:static inset-y-0 left-0 z-50 w-80 transform transition-transform duration-200 ease-in-out bg-white border-r border-slate-200",
          sidebarOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <NovaSidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          onSelectConversation={loadConversation}
          onNewConversation={handleNewConversation}
          onDeleteConversation={handleDeleteConversation}
          onRenameConversation={handleRenameConversation}
          isLoading={conversationsLoading}
        />
      </aside>

      {/* Main chat area */}
      <main className="flex-1 flex flex-col min-w-0 lg:pl-0">
        {/* Mobile header with sidebar toggle */}
        <header className="lg:hidden flex items-center justify-between px-4 py-3 border-b border-slate-200 bg-white sticky top-0 z-10">
          <button
            onClick={() => setSidebarOpen(true)}
            className="p-2 rounded-lg text-slate-500 hover:bg-slate-100"
            aria-label="Open conversations"
          >
            <Menu size={24} />
          </button>
          <h1 className="text-lg font-semibold text-deep-forest">Nova</h1>
          <div className="w-10" />
        </header>

        {/* Desktop header */}
        <header className="hidden lg:flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-white sticky top-0 z-10">
          <div className="flex items-center gap-3">
            <NovaMascot size="sm" variant="focused" />
            <div>
              <h1 className="text-xl font-bold text-deep-forest">Nova</h1>
              <p className="text-xs text-emerald">Your AI growth mentor</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={loadHealth}
              className="p-2 rounded-lg text-emerald hover:bg-slate-100"
              aria-label="Refresh Nova status"
              disabled={healthLoading}
            >
              <RefreshCw size={16} className={healthLoading ? "animate-spin" : ""} />
            </button>
            {!healthLoading && health?.nova_ready && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald/10 px-2.5 py-1 text-xs font-medium text-emerald-700">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald" />
                Online
              </span>
            )}
            {!healthLoading && !health?.nova_ready && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-danger/10 px-2.5 py-1 text-xs font-medium text-danger">
                <span className="h-1.5 w-1.5 rounded-full bg-danger" />
                Offline
              </span>
            )}
          </div>
        </header>

        {/* Chat area */}
        <div className="flex-1 flex flex-col overflow-hidden min-h-0 bg-background">
          {/* Main chat area */}
          <div className="flex-1 flex flex-col overflow-hidden min-h-0 bg-background">
            {/* Empty state when no conversation selected */}
            {activeConversationId === null && (
              <div className="flex-1 flex flex-col items-center justify-center p-8">
                <NovaMascot size="xl" variant="default" className="mb-6" />
                <h2 className="text-2xl font-bold text-deep-forest text-center mb-2">Start a conversation with Nova</h2>
                <p className="text-slate-500 text-center max-w-md mb-8">
                  Select a conversation from the sidebar or start a new one. Nova is here to help you plan, learn, and grow.
                </p>
                <div className="space-y-3 sm:flex sm:gap-3 w-full max-w-md">
                  <Button
                    variant="primary"
                    size="lg"
                    leftIcon={<SparklesIcon size={18} />}
                    className="w-full sm:w-auto"
                    onClick={handleNewConversation}
                  >
                    New Conversation
                  </Button>
                </div>

                {/* Quick Actions */}
                <div className="mt-10 w-full max-w-2xl">
                  <h3 className="text-lg font-semibold text-deep-forest text-center mb-4">Quick actions</h3>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {quickActions.map((action, index) => (
                      <button
                        key={index}
                        onClick={() => {
                          handleNewConversation();
                          // TODO: Pre-fill prompt
                        }}
                        className="flex items-center gap-3 px-4 py-3 text-sm font-medium text-slate-600 hover:bg-white hover:text-deep-forest rounded-lg transition-colors text-left shadow-sm border border-slate-200/60 w-full justify-start"
                      >
                        <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-10 text-emerald-800">
                          <action.icon size={18} />
                        </span>
                        <span className="text-left">{action.label}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* Active conversation chat */}
            {activeConversationId !== null && (
              <div className="flex-1 flex flex-col min-h-0">
                {/* Conversation header */}
                <div className="flex items-center gap-3 px-6 py-4 border-b border-slate-200 bg-white">
                  <button
                    onClick={() => setSidebarOpen(true)}
                    className="lg:hidden p-2 rounded-lg text-slate-500 hover:bg-slate-100"
                    aria-label="Open conversations"
                  >
                    <Menu size={22} />
                  </button>
                  <div className="flex-1 min-w-0">
                    <h2 className="font-semibold text-deep-forest truncate">
                      {activeConversation?.title || "New Conversation"}
                    </h2>
                    <p className="text-xs text-slate-500">
                      {activeConversation?.messages.length ?? 0} messages
                    </p>
                  </div>
                </div>

                {/* Chat component */}
                <NovaChat
                  conversationId={activeConversationId}
                  initialMessages={activeConversation?.messages || []}
                  onConversationCreated={handleConversationCreated}
                  className="flex-1 min-h-0"
                />
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}