"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Plus, Trash2, Edit2, MessageSquare, X, Loader2 } from "lucide-react";
import { useState } from "react";
import { Conversation } from "@/lib/types";
import { getConversations, deleteConversation, updateConversationTitle } from "@/lib/api";
import { cn } from "@/lib/utils";

interface NovaSidebarProps {
  conversations: Conversation[];
  activeConversationId: number | null;
  onSelectConversation: (id: number) => void;
  onNewConversation: () => void;
  onDeleteConversation: (id: number) => void;
  onRenameConversation: (id: number, title: string) => void;
  isLoading?: boolean;
}

export function NovaSidebar({
  conversations,
  activeConversationId,
  onSelectConversation,
  onNewConversation,
  onDeleteConversation,
  onRenameConversation,
  isLoading = false,
}: NovaSidebarProps) {
  const [renamingId, setRenamingId] = useState<number | null>(null);
  const [renameInput, setRenameInput] = useState("");

  const handleRenameStart = (conversation: Conversation) => {
    setRenamingId(conversation.id);
    setRenameInput(conversation.title || "");
  };

  const handleRenameConfirm = async (conversationId: number) => {
    if (renameInput.trim()) {
      await onRenameConversation(conversationId, renameInput.trim());
    }
    setRenamingId(null);
    setRenameInput("");
  };

  const handleRenameCancel = () => {
    setRenamingId(null);
    setRenameInput("");
  };

  const handleKeyDown = (e: React.KeyboardEvent, conversationId: number) => {
    if (e.key === "Enter") {
      handleRenameConfirm(conversationId);
    } else if (e.key === "Escape") {
      handleRenameCancel();
    }
  };

  return (
    <div className="flex flex-col h-full border-r border-slate-200 bg-white">
      {/* Header */}
      <div className="flex items-center justify-between p-4 border-b border-slate-200">
        <h2 className="text-lg font-semibold text-deep-forest">Conversations</h2>
        <Button
          variant="ghost"
          size="sm"
          onClick={onNewConversation}
          className="h-8 w-8 p-0"
          aria-label="New conversation"
        >
          <Plus size={18} className="text-emerald-700" />
        </Button>
      </div>

      {/* Conversation List */}
      <div className="flex-1 overflow-y-auto p-2">
        {isLoading ? (
          <div className="flex items-center justify-center h-full">
            <Loader2 className="h-6 w-6 animate-spin text-emerald-500" />
          </div>
        ) : conversations.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full text-center px-4">
            <MessageSquare className="h-12 w-12 text-slate-300 mb-3" />
            <p className="text-sm text-slate-500">No conversations yet</p>
            <p className="text-xs text-slate-400 mt-1">
              Start a new chat with Nova
            </p>
          </div>
        ) : (
          <ul className="space-y-1" role="listbox">
            {conversations.map((conversation) => (
              <li key={conversation.id} className="group relative">
                <button
                  onClick={() => onSelectConversation(conversation.id)}
                  className={cn(
                    "w-full text-left px-3 py-2.5 rounded-xl transition-colors",
                    "hover:bg-slate-100 focus:outline-none focus:ring-2 focus:ring-primary/20",
                    activeConversationId === conversation.id
                      ? "bg-mist text-deep-forest"
                      : "text-slate-700 hover:text-deep-forest"
                  )}
                  role="option"
                  aria-selected={activeConversationId === conversation.id}
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <MessageSquare
                      className={cn(
                        "h-4 w-4 flex-shrink-0",
                        activeConversationId === conversation.id
                          ? "text-emerald-500"
                          : "text-slate-400"
                      )}
                    />
                    <span className="truncate text-sm font-medium">
                      {conversation.title || "Untitled conversation"}
                    </span>
                  </div>
                  {conversation.updated_at && (
                    <div className="mt-1 text-xs text-slate-400 truncate">
                      {new Date(conversation.updated_at).toLocaleDateString()}
                    </div>
                  )}
                </button>

                {/* Hover actions */}
                <div className="absolute right-2 top-1/2 -translate-y-1/2 flex items-center gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                  {renamingId === conversation.id ? (
                    <div className="flex items-center gap-1">
                      <Input
                        value={renameInput}
                        onChange={(e) => setRenameInput(e.target.value)}
                        onKeyDown={(e) => handleKeyDown(e, conversation.id)}
                        onBlur={() => handleRenameConfirm(conversation.id)}
                        autoFocus
                        className="w-32 h-7 text-xs px-2"
                        placeholder="New title"
                      />
                    </div>
                  ) : (
                    <>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          handleRenameStart(conversation);
                        }}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
                        aria-label="Rename conversation"
                      >
                        <Edit2 size={14} />
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteConversation(conversation.id);
                        }}
                        className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors"
                        aria-label="Delete conversation"
                      >
                        <Trash2 size={14} />
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>

      {/* Footer */}
      <div className="p-3 border-t border-slate-200">
        <p className="text-xs text-slate-500 text-center">
          Conversations are saved automatically
        </p>
      </div>
    </div>
  );
}