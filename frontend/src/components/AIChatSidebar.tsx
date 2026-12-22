"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  clearAIChatHistory,
  fetchAIChatHistory,
  sendAIChatMessage,
  type ChatMessage,
} from "@/lib/api";
import { CHAT_MESSAGE_MAX_LENGTH } from "@/lib/limits";

type AIChatSidebarProps = {
  boardId: string;
  onBoardUpdate: () => Promise<boolean>;
};

const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "An unexpected error occurred.";

export const AIChatSidebar = ({
  boardId,
  onBoardUpdate,
}: AIChatSidebarProps) => {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoadingHistory, setIsLoadingHistory] = useState(true);
  const [isSending, setIsSending] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let isMounted = true;
    void fetchAIChatHistory(boardId)
      .then((history) => {
        if (isMounted) {
          setMessages(history);
        }
      })
      .catch((reason: unknown) => {
        if (isMounted) {
          setError(`Could not load chat history: ${errorMessage(reason)}`);
        }
      })
      .finally(() => {
        if (isMounted) {
          setIsLoadingHistory(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [boardId]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const message = input.trim();
    if (!message || isSending) {
      return;
    }

    setIsSending(true);
    setError(null);
    try {
      const response = await sendAIChatMessage(boardId, message);
      // A reply for a board the user has left must not reload that board.
      if (!isMountedRef.current) {
        return;
      }
      setMessages((current) => [
        ...current,
        { role: "user", content: message },
        { role: "assistant", content: response.message },
      ]);
      setInput("");
      if (!(await onBoardUpdate())) {
        setError("Your reply arrived, but the board could not be refreshed.");
      }
    } catch (reason) {
      setError(`Could not send your message: ${errorMessage(reason)}`);
    } finally {
      setIsSending(false);
    }
  };

  const handleClear = async () => {
    if (
      isSending ||
      isClearing ||
      messages.length === 0 ||
      !window.confirm("Clear the whole conversation?")
    ) {
      return;
    }

    setIsClearing(true);
    setError(null);
    try {
      await clearAIChatHistory(boardId);
      setMessages([]);
    } catch (reason) {
      setError(`Could not clear chat: ${errorMessage(reason)}`);
    } finally {
      setIsClearing(false);
    }
  };

  return (
    <aside
      aria-label="AI chat"
      className="flex h-[70vh] min-h-[420px] max-h-[640px] w-full flex-col overflow-hidden rounded-[28px] border border-[var(--stroke)] bg-white/90 p-5 shadow-[var(--shadow)] backdrop-blur xl:sticky xl:top-6 xl:h-[calc(100vh-3rem)] xl:min-h-0 xl:max-h-none"
    >
      <header className="shrink-0 border-b border-[var(--stroke)] pb-4">
        <p className="text-xs font-semibold uppercase tracking-[0.3em] text-[var(--gray-text)]">
          Board assistant
        </p>
        <div className="mt-2 flex items-center justify-between gap-3">
          <h2 className="font-display text-xl font-semibold text-[var(--navy-dark)]">
            AI chat
          </h2>
          <button
            type="button"
            onClick={() => void handleClear()}
            disabled={isSending || isClearing || messages.length === 0}
            className="rounded-full border border-[var(--stroke)] px-3 py-1.5 text-xs font-semibold text-[var(--gray-text)] transition hover:border-[var(--primary-blue)] hover:text-[var(--navy-dark)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            Clear chat
          </button>
        </div>
        <p className="mt-2 text-sm leading-5 text-[var(--gray-text)]">
          Ask questions or request changes to your board.
        </p>
      </header>

      <div
        role="log"
        aria-label="Conversation history"
        aria-live="polite"
        className="my-4 min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain"
      >
        {isLoadingHistory && (
          <p role="status" className="text-sm text-[var(--gray-text)]">
            Loading conversation...
          </p>
        )}
        {!isLoadingHistory && messages.length === 0 && (
          <p className="rounded-2xl bg-[var(--surface)] p-3 text-sm text-[var(--gray-text)]">
            Your conversation will appear here.
          </p>
        )}
        {messages.map((message, index) => (
          <div
            key={`${index}-${message.role}`}
            className={`max-w-[95%] rounded-2xl px-3 py-2 text-sm leading-5 ${
              message.role === "user"
                ? "ml-auto bg-[var(--primary-blue)] text-white"
                : "mr-auto border border-[var(--stroke)] bg-[var(--surface)] text-[var(--navy-dark)]"
            }`}
          >
            <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.15em] opacity-75">
              {message.role === "user" ? "You" : "Assistant"}
            </p>
            <p className="whitespace-pre-wrap break-words">{message.content}</p>
          </div>
        ))}
        {isSending && (
          <p role="status" className="text-sm text-[var(--gray-text)]">
            Thinking...
          </p>
        )}
      </div>

      {error && (
        <p
          role="alert"
          className="mb-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800"
        >
          {error}
        </p>
      )}

      <form
        onSubmit={(event) => void handleSubmit(event)}
        className="shrink-0 space-y-3"
      >
        <label
          htmlFor="ai-chat-message"
          className="block text-sm font-semibold text-[var(--navy-dark)]"
        >
          Message
        </label>
        <textarea
          id="ai-chat-message"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ask about your board..."
          maxLength={CHAT_MESSAGE_MAX_LENGTH}
          rows={3}
          disabled={isLoadingHistory || isSending}
          className="w-full resize-y rounded-xl border border-[var(--stroke)] bg-white px-3 py-2 text-sm text-[var(--navy-dark)] outline-none transition focus:border-[var(--primary-blue)] disabled:bg-[var(--surface)]"
        />
        <button
          type="submit"
          disabled={isLoadingHistory || isSending || !input.trim()}
          className="w-full rounded-full bg-[var(--secondary-purple)] px-5 py-3 text-sm font-semibold text-white transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {isSending ? "Sending..." : "Send"}
        </button>
      </form>
    </aside>
  );
};
