"use client";

import { NovaChat } from "@/components/nova-chat";
import { NovaSidebar } from "@/components/nova-sidebar";
import { ProtectedRoute } from "@/components/protected-route";
import { getAIHealth, getConversations, getConversation, deleteConversation, updateConversationTitle } from "@/lib/api";
import { AIHealthResponse, Conversation, ConversationDetail, Message } from "@/lib/types";
import { RefreshCw, Menu } from "lucide-react";
import { NovaMascot } from "@/components/nova-mascot";
import { useEffect, useState, useCallback } from "react";
import { cn } from "@/lib/utils";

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

  return (
    <div className="flex h-full min-h-[calc(100vh-4rem)]">
      {/* Mobile sidebar overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Left sidebar column: conversation list with subtle hover states, no glass blur */}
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

      {/* Main chat area: centered max-width chat bubbles, opaque surfaces */}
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

        {/* Desktop header - opaque surface, no glass blur */}
        <header className="hidden lg:flex items-center justify-between px-8 py-4 border-b border-slate-200 bg-white sticky top-0 z-10">
          <div className="flex items-center gap-3">
            <NovaMascot size="sm" variant="focused" />
            <div>
              <h1 className="text-xl font-bold text-deep-forest">Nova</h1>
              <p className="text-xs text-slate-green">Your AI growth mentor</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={loadHealth}
              className="p-2 rounded-lg text-slate-green hover:bg-slate-100"
              aria-label="Refresh Nova status"
              disabled={healthLoading}
            >
              <RefreshCw size={16} className={healthLoading ? "animate-spin" : ""} />
            </button>
            {!healthLoading && health?.nova_ready && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-2.5 py-1 text-xs font-medium text-success">
                <span className="h-1.5 w-1.5 rounded-full bg-success" />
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

        {/* Chat area - centered max-width chat bubbles, Mist background */}
        <div className="flex-1 flex flex-col overflow-hidden min-h-0 bg-mist">
          <NovaChat
            conversationId={activeConversationId}
            initialMessages={activeConversation?.messages || []}
            onConversationCreated={handleConversationCreated}
            className="flex-1 min-h-0"
          />
        </div>
      </main>
    </div>
  );
}