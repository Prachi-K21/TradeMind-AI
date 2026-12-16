import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Bot,
  History,
  Loader2,
  MessageSquare,
  Plus,
  RefreshCw,
  SendHorizontal,
  Sparkles,
  User,
  X,
} from 'lucide-react';
import {
  createResearchConversation,
  fetchAssistantHealth,
  fetchResearchConversationDetail,
  fetchResearchConversations,
  sendAssistantChat,
} from '../services/api';
import AssistantMessageText from '../components/assistant/AssistantMessageText';
import EvidencePanel from '../components/assistant/EvidencePanel';

const ACTIVE_CONVERSATION_STORAGE_KEY = 'trademind.assistant.activeConversationId';
const MAX_MESSAGE_LENGTH = 4000;

const SUGGESTED_QUESTIONS = [
  'Why did SmartTrend generate this SELL?',
  'How does the strategy perform in high volatility?',
  'What are the biggest weaknesses of this strategy?',
  'Explain the latest historical BUY signal.',
  'What does a 0.45 profit factor mean?',
];

function fmtTimestamp(ts) {
  if (!ts) return '';
  const cleaned = String(ts).replace('T', ' ').replace('Z', '');
  return cleaned.length >= 16 ? `${cleaned.slice(0, 16)} UTC` : `${cleaned} UTC`;
}

function buildConversationTitle(message) {
  const compact = String(message || '')
    .replace(/\s+/g, ' ')
    .trim();
  if (!compact) return 'New Research Conversation';
  return compact.length > 72 ? `${compact.slice(0, 69).trimEnd()}…` : compact;
}

function formatAssistantError(err) {
  if (!err) {
    return 'Something went wrong while contacting the AI Research Assistant.';
  }
  if (err.code === 'OFFLINE' || err.message?.includes('Unable to connect to FastAPI backend')) {
    return 'Backend API is offline. Start the FastAPI server on port 8000 and try again.';
  }
  if (err.code === 'TIMEOUT' || err.status === 504) {
    return 'Gemini took too long to respond (request timed out). Please try again or ask a shorter question.';
  }
  if (err.status === 429) {
    if (err.retryAfterSeconds) {
      const unit = err.retryAfterSeconds === 1 ? 'second' : 'seconds';
      return `You're sending messages too quickly. Please wait ${err.retryAfterSeconds} ${unit} before trying again.`;
    }
    if (err.message && err.message.toLowerCase().includes('too quickly')) {
      return err.message;
    }
    if (err.message && err.message.toLowerCase().includes('quota')) {
      return 'Gemini API quota limit has been reached. Please wait a little before trying again.';
    }
    return "You're sending messages too quickly. Please wait a little before trying again.";
  }
  if (err.status === 503) {
    return (
      err.message ||
      'Gemini is not configured on the backend. Add GEMINI_API_KEY to backend/.env and restart FastAPI.'
    );
  }
  if (err.status === 502) {
    return err.message || 'The Gemini service returned an upstream error. Please try again.';
  }
  if (err.status === 404) {
    return 'This conversation could not be found in local storage. Start a new conversation to continue.';
  }
  return err.message || 'Unable to complete the request. Please try again.';
}

function readStoredConversationId() {
  try {
    const raw = window.localStorage.getItem(ACTIVE_CONVERSATION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = Number.parseInt(raw, 10);
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
  } catch {
    return null;
  }
}

function writeStoredConversationId(id) {
  try {
    if (id && Number.isInteger(id) && id > 0) {
      window.localStorage.setItem(ACTIVE_CONVERSATION_STORAGE_KEY, String(id));
    } else {
      window.localStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota or private-mode restrictions
  }
}

export default function AiAssistantPage() {
  const [assistantHealth, setAssistantHealth] = useState(null);
  const [backendOffline, setBackendOffline] = useState(false);
  const [checkingHealth, setCheckingHealth] = useState(true);

  const [conversations, setConversations] = useState([]);
  const [loadingList, setLoadingList] = useState(true);

  const [activeConversation, setActiveConversation] = useState(null);
  const [loadingThread, setLoadingThread] = useState(false);

  const [draft, setDraft] = useState('');
  const [pendingUserMessage, setPendingUserMessage] = useState(null);
  const [isSending, setIsSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState(null);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);

  const sendingRef = useRef(false);
  const messagesEndRef = useRef(null);
  const textareaRef = useRef(null);

  const isGeminiMisconfigured =
    !backendOffline && assistantHealth?.status === 'misconfigured';
  const isAssistantUnavailable = backendOffline || isGeminiMisconfigured;

  const resizeTextarea = useCallback((el) => {
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 152)}px`;
  }, []);

  const refreshConversationList = useCallback(async ({ signal } = {}) => {
    const page = await fetchResearchConversations({ limit: 50, offset: 0, signal });
    const items = Array.isArray(page?.items) ? page.items : [];
    setConversations(items);
    return items;
  }, []);

  const loadWorkspace = useCallback(
    async ({ signal, restoreSavedThread = true } = {}) => {
      setCheckingHealth(true);
      setLoadingList(true);
      setErrorBanner(null);

      try {
        const [healthPayload, convPage] = await Promise.all([
          fetchAssistantHealth({ signal }),
          fetchResearchConversations({ limit: 50, offset: 0, signal }),
        ]);

        setAssistantHealth(healthPayload);
        setBackendOffline(false);

        const items = Array.isArray(convPage?.items) ? convPage.items : [];
        setConversations(items);

        if (restoreSavedThread) {
          const savedId = readStoredConversationId();
          if (savedId && items.some((c) => c.id === savedId)) {
            setLoadingThread(true);
            try {
              const detail = await fetchResearchConversationDetail(savedId, { signal });
              setActiveConversation(detail);
            } catch (threadErr) {
              if (threadErr?.name !== 'AbortError') {
                writeStoredConversationId(null);
                setActiveConversation(null);
              }
            } finally {
              setLoadingThread(false);
            }
          } else if (savedId) {
            writeStoredConversationId(null);
          }
        }
      } catch (err) {
        if (err?.name === 'AbortError') return;
        const offline =
          err?.code === 'OFFLINE' ||
          err?.message?.includes('Unable to connect to FastAPI backend');
        setBackendOffline(offline);
        setAssistantHealth(null);
        setErrorBanner(formatAssistantError(err));
      } finally {
        setCheckingHealth(false);
        setLoadingList(false);
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    loadWorkspace({ signal: controller.signal, restoreSavedThread: true });
    return () => controller.abort();
  }, [loadWorkspace]);

  // Smoothly auto-scroll whenever messages or loading bubble update
  const messageCount = activeConversation?.messages?.length || 0;
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messageCount, pendingUserMessage, isSending, activeConversation?.id]);

  // Keep textarea height synced with draft
  useEffect(() => {
    resizeTextarea(textareaRef.current);
  }, [draft, resizeTextarea]);

  const handleStartNewConversation = () => {
    if (sendingRef.current) return;
    setActiveConversation(null);
    setPendingUserMessage(null);
    setErrorBanner(null);
    writeStoredConversationId(null);
    setMobileHistoryOpen(false);
    window.setTimeout(() => textareaRef.current?.focus(), 0);
  };

  const handleOpenConversation = async (conversationId) => {
    if (sendingRef.current) return;
    if (activeConversation?.id === conversationId) {
      setMobileHistoryOpen(false);
      return;
    }

    setLoadingThread(true);
    setErrorBanner(null);
    setMobileHistoryOpen(false);

    try {
      const detail = await fetchResearchConversationDetail(conversationId);
      setActiveConversation(detail);
      writeStoredConversationId(detail.id);
    } catch (err) {
      if (err?.status === 404) {
        writeStoredConversationId(null);
      }
      setErrorBanner(formatAssistantError(err));
    } finally {
      setLoadingThread(false);
    }
  };

  const submitMessage = async (rawText) => {
    const text = String(rawText || '').trim();
    if (!text) return;
    if (sendingRef.current) return;

    if (text.length > MAX_MESSAGE_LENGTH) {
      setErrorBanner(
        `Your message is too long (${text.length} characters). Please keep questions under ${MAX_MESSAGE_LENGTH} characters.`,
      );
      return;
    }

    if (backendOffline) {
      setErrorBanner(
        'Backend API is offline. Start the FastAPI server on port 8000 and refresh to chat.',
      );
      return;
    }

    if (isGeminiMisconfigured) {
      setErrorBanner(
        'Gemini is not configured on the backend. Add GEMINI_API_KEY to backend/.env and restart FastAPI.',
      );
      return;
    }

    sendingRef.current = true;
    setIsSending(true);
    setErrorBanner(null);
    setDraft('');
    setPendingUserMessage({
      id: `pending-${Date.now()}`,
      role: 'user',
      content: text,
      created_at: new Date().toISOString(),
    });

    let targetConversation = activeConversation;
    let createdNewThread = false;

    try {
      // Reuse existing B9.1 POST /api/research/conversations when starting a fresh chat
      if (!targetConversation) {
        targetConversation = await createResearchConversation({
          title: buildConversationTitle(text),
        });
        createdNewThread = true;
        setActiveConversation(targetConversation);
        writeStoredConversationId(targetConversation.id);
      }

      // Send grounded question through FastAPI -> Gemini (POST /api/assistant/chat)
      const chatRes = await sendAssistantChat({
        conversationId: targetConversation.id,
        message: text,
      });

      const persistedUserMsg = {
        id: chatRes.user_message_id,
        conversation_id: chatRes.conversation_id,
        role: 'user',
        content: text,
        created_at: chatRes.created_at,
        evidence_metadata: null,
      };

      const persistedAssistantMsg = {
        id: chatRes.assistant_message_id,
        conversation_id: chatRes.conversation_id,
        role: 'assistant',
        content: chatRes.reply,
        created_at: chatRes.created_at,
        evidence_metadata: chatRes.evidence_metadata || null,
      };

      setActiveConversation((prev) => {
        const base =
          prev && prev.id === chatRes.conversation_id ? prev : targetConversation;
        const existingMessages = Array.isArray(base?.messages) ? base.messages : [];
        return {
          ...base,
          updated_at: chatRes.created_at,
          messages: [...existingMessages, persistedUserMsg, persistedAssistantMsg],
        };
      });

      setPendingUserMessage(null);

      // Sync persisted conversation list order and message counts in the background
      try {
        await refreshConversationList();
      } catch {
        // Non-blocking refresh failure; current conversation is already updated
      }
    } catch (err) {
      setPendingUserMessage(null);
      setDraft(text);
      setErrorBanner(formatAssistantError(err));

      if (err?.code === 'OFFLINE') {
        setBackendOffline(true);
      }
      if (err?.status === 503) {
        setAssistantHealth((prev) =>
          prev
            ? { ...prev, status: 'misconfigured', gemini_configured: false }
            : { status: 'misconfigured', gemini_configured: false },
        );
      }
      if (createdNewThread) {
        try {
          await refreshConversationList();
        } catch {
          // Ignore background refresh error
        }
      }
    } finally {
      sendingRef.current = false;
      setIsSending(false);
    }
  };

  const handleFormSubmit = (e) => {
    e.preventDefault();
    submitMessage(draft);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (!isSending && draft.trim() && !isAssistantUnavailable) {
        submitMessage(draft);
      }
    }
  };

  const handleSelectSuggestedQuestion = (question) => {
    if (sendingRef.current) return;
    if (isAssistantUnavailable) {
      setDraft(question);
      textareaRef.current?.focus();
      return;
    }
    submitMessage(question);
  };

  const persistedMessages = Array.isArray(activeConversation?.messages)
    ? activeConversation.messages
    : [];
  const showWelcome = !loadingThread && persistedMessages.length === 0 && !pendingUserMessage;

  const statusBadge = (() => {
    if (checkingHealth) {
      return {
        dot: 'bg-signal-warning',
        text: 'Checking Assistant…',
        classes: 'border-border-subtle bg-obsidian-900 text-slate-400',
      };
    }
    if (backendOffline) {
      return {
        dot: 'bg-signal-negative',
        text: 'Backend Offline',
        classes: 'border-signal-negative/40 bg-signal-negative/10 text-red-200',
      };
    }
    if (assistantHealth?.status === 'misconfigured') {
      return {
        dot: 'bg-signal-warning',
        text: 'Gemini Not Configured',
        classes: 'border-signal-warning/40 bg-signal-warning/10 text-amber-200',
      };
    }
    if (assistantHealth?.status === 'degraded') {
      return {
        dot: 'bg-signal-warning',
        text: `Partial Data · ${assistantHealth.gemini_model || 'Gemini'}`,
        classes: 'border-signal-warning/40 bg-signal-warning/10 text-amber-200',
      };
    }
    return {
      dot: 'bg-signal-positive',
      text: `Ready · ${assistantHealth?.gemini_model || 'Gemini'}`,
      classes: 'border-border-subtle bg-obsidian-900 text-slate-200',
    };
  })();

  const renderConversationList = () => (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-border-subtle/80 px-3.5 py-3">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-3.5 w-3.5 text-accent-cyan-bright" />
          <span className="text-xs font-semibold text-slate-200">Conversations</span>
          <span className="quant-mono text-[11px] text-slate-500">{conversations.length}</span>
        </div>

        <button
          type="button"
          onClick={() => loadWorkspace({ restoreSavedThread: false })}
          disabled={loadingList || isSending}
          className="rounded p-1 text-slate-400 transition-colors hover:bg-obsidian-800 hover:text-slate-100 disabled:opacity-50"
          title="Refresh saved conversations"
          aria-label="Refresh saved conversations"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loadingList ? 'animate-spin' : ''}`} />
        </button>
      </div>

      <div className="p-3">
        <button
          type="button"
          onClick={handleStartNewConversation}
          disabled={isSending}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-accent-purple px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          New Conversation
        </button>
      </div>

      <div className="assistant-scrollbar flex-1 overflow-y-auto px-3 pb-3">
        {loadingList ? (
          <div className="flex items-center justify-center gap-2 py-8 text-xs text-slate-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-purple" />
            Loading history…
          </div>
        ) : conversations.length > 0 ? (
          <div className="space-y-1.5">
            {conversations.map((conv) => {
              const isSelected = activeConversation?.id === conv.id;
              return (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => handleOpenConversation(conv.id)}
                  disabled={isSending}
                  className={`w-full rounded-lg border px-3 py-2.5 text-left transition-colors disabled:opacity-60 ${
                    isSelected
                      ? 'border-accent-purple/55 bg-accent-purple/12 text-slate-100'
                      : 'border-transparent bg-obsidian-900/50 text-slate-300 hover:border-border-subtle hover:bg-obsidian-900'
                  }`}
                >
                  <div className="truncate text-xs font-medium">{conv.title}</div>
                  <div className="mt-1 flex items-center justify-between gap-2 text-[10px] text-slate-500">
                    <span className="quant-mono truncate">{fmtTimestamp(conv.updated_at)}</span>
                    <span className="quant-mono shrink-0">
                      {conv.message_count} {conv.message_count === 1 ? 'msg' : 'msgs'}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        ) : (
          <div className="rounded-lg border border-border-subtle/60 bg-obsidian-950/50 px-3.5 py-6 text-center text-xs text-slate-400">
            No saved conversations yet. Ask a question to start your first research thread.
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      {/* Compact Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-semibold tracking-tight text-slate-100 sm:text-xl">
            AI Research Assistant
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Ask plain-language questions grounded in verified historical BTC-USD signals,
            backtests, and market regimes.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setMobileHistoryOpen((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500 lg:hidden"
          >
            <History className="h-3.5 w-3.5 text-accent-cyan-bright" />
            History ({conversations.length})
          </button>

          <span
            className="rounded-md border border-accent-cyan/30 bg-accent-cyan/10 px-2.5 py-1.5 text-[11px] font-medium text-accent-cyan-bright"
            title="All research evidence comes from static historical Coinbase BTC-USD 15m data, not a live feed."
          >
            Historical Data Only
          </span>

          <span
            className={`inline-flex items-center gap-2 rounded-md border px-2.5 py-1.5 text-[11px] font-medium ${statusBadge.classes}`}
          >
            <span className={`h-2 w-2 rounded-full ${statusBadge.dot}`} aria-hidden="true" />
            <span className="quant-mono">{statusBadge.text}</span>
          </span>
        </div>
      </div>

      {/* Configuration / Offline Warning Banner */}
      {isGeminiMisconfigured && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-signal-warning/40 bg-signal-warning/10 px-4 py-3 text-xs text-amber-100"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-signal-warning" />
            <div>
              <span className="font-semibold">Gemini API key is not configured.</span>{' '}
              <span className="text-amber-200/90">
                Add <code className="quant-mono">GEMINI_API_KEY</code> to{' '}
                <code className="quant-mono">backend/.env</code> and restart FastAPI to enable chat.
                Your saved conversation history remains viewable below.
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => loadWorkspace({ restoreSavedThread: false })}
            className="rounded-md border border-signal-warning/40 bg-obsidian-950/60 px-2.5 py-1 text-[11px] font-medium text-amber-100 hover:bg-obsidian-900"
          >
            Re-check
          </button>
        </div>
      )}

      {/* Mobile Collapsible History Drawer */}
      {mobileHistoryOpen && (
        <div className="quant-panel max-h-72 overflow-hidden lg:hidden">
          {renderConversationList()}
        </div>
      )}

      {/* Main Responsive Workspace */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left: Conversation History Sidebar (Desktop) */}
        <aside className="quant-panel hidden h-[calc(100vh-14.5rem)] min-h-[480px] max-h-[780px] overflow-hidden lg:col-span-4 lg:block xl:col-span-3">
          {renderConversationList()}
        </aside>

        {/* Right: Spacious Chat Area */}
        <section className="quant-panel flex h-[calc(100vh-14.5rem)] min-h-[460px] max-h-[780px] flex-col overflow-hidden lg:col-span-8 lg:min-h-[480px] xl:col-span-9">
          {/* Chat Thread Header */}
          <div className="flex shrink-0 items-center justify-between gap-3 border-b border-border-subtle/80 px-4 py-3 sm:px-5">
            <div className="min-w-0">
              <h3 className="truncate text-sm font-semibold text-slate-100">
                {activeConversation ? activeConversation.title : 'New Research Conversation'}
              </h3>
              <p className="quant-mono mt-0.5 text-[11px] text-slate-500">
                {activeConversation
                  ? `Thread #${activeConversation.id} · Updated ${fmtTimestamp(activeConversation.updated_at)}`
                  : 'COINBASE:BTCUSD · 15m Historical Research Context'}
              </p>
            </div>

            {activeConversation && (
              <button
                type="button"
                onClick={handleStartNewConversation}
                disabled={isSending}
                className="inline-flex shrink-0 items-center gap-1 rounded-md border border-border-subtle bg-obsidian-900 px-2.5 py-1 text-xs font-medium text-slate-300 transition-colors hover:border-slate-500 hover:text-slate-100 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
                New
              </button>
            )}
          </div>

          {/* Scrollable Message Stream */}
          <div className="assistant-scrollbar min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6 sm:py-5">
            {loadingThread ? (
              <div className="flex min-h-full flex-col items-center justify-center gap-2.5 text-xs text-slate-400">
                <Loader2 className="h-5 w-5 animate-spin text-accent-purple" />
                <span>Loading conversation history…</span>
              </div>
            ) : showWelcome ? (
              <div className="mx-auto flex min-h-full max-w-2xl flex-col">
                <div className="my-auto py-2 sm:py-4">
                  <div className="flex items-start gap-3 sm:gap-3.5">
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-accent-purple/35 bg-accent-purple/12 text-accent-purple sm:h-9 sm:w-9">
                      <Bot className="h-4 w-4 sm:h-5 sm:w-5" />
                    </div>
                    <div className="min-w-0">
                      <h4 className="text-[15px] font-semibold leading-snug text-slate-100 sm:text-base">
                        Welcome to your TradeMind AI Research Analyst
                      </h4>
                      <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
                        Ask questions about historical SmartTrend signals, strategy performance
                        before and after trading costs, or market regime patterns. Every response
                        cites the exact local research sources used and never invents market values.
                      </p>
                    </div>
                  </div>

                  {/* Clickable Suggested Questions */}
                  <div className="mt-4 sm:mt-6">
                    <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-slate-400 sm:mb-2.5">
                      <Sparkles className="h-3.5 w-3.5 text-accent-cyan-bright" />
                      Try asking a research question
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {SUGGESTED_QUESTIONS.map((question) => (
                        <button
                          key={question}
                          type="button"
                          onClick={() => handleSelectSuggestedQuestion(question)}
                          disabled={isSending}
                          className="rounded-lg border border-border-subtle/80 bg-obsidian-900/70 px-3 py-2 text-left text-xs text-slate-200 transition-colors hover:border-accent-purple/50 hover:bg-obsidian-900 hover:text-white disabled:opacity-50 sm:px-3.5 sm:py-2.5"
                        >
                          {question}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mx-auto max-w-3xl space-y-5">
                {persistedMessages.map((msg) => {
                  const isUser = msg.role === 'user';
                  return (
                    <div
                      key={msg.id}
                      className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
                    >
                      {!isUser && (
                        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-accent-cyan/30 bg-accent-cyan/10 text-accent-cyan-bright">
                          <Bot className="h-4 w-4" />
                        </div>
                      )}

                      <div
                        className={`min-w-0 ${
                          isUser
                            ? 'max-w-[82%] rounded-2xl rounded-tr-sm border border-accent-purple/35 bg-accent-purple/15 px-4 py-3 text-[13px] text-slate-100'
                            : 'w-full max-w-[92%] rounded-2xl rounded-tl-sm border border-border-subtle/80 bg-obsidian-900/80 px-4 py-3.5 text-slate-200'
                        }`}
                      >
                        <div className="mb-1.5 flex items-center justify-between gap-3 text-[10px] text-slate-400">
                          <span className="font-medium uppercase tracking-wider text-slate-400">
                            {isUser ? 'You' : 'Research Assistant'}
                          </span>
                          {msg.created_at && (
                            <span className="quant-mono text-slate-500">
                              {fmtTimestamp(msg.created_at)}
                            </span>
                          )}
                        </div>

                        {isUser ? (
                          <p className="whitespace-pre-wrap leading-relaxed text-slate-100">
                            {msg.content}
                          </p>
                        ) : (
                          <>
                            <AssistantMessageText content={msg.content} />
                            <EvidencePanel evidence={msg.evidence_metadata} />
                          </>
                        )}
                      </div>

                      {isUser && (
                        <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-accent-purple/35 bg-accent-purple/15 text-purple-200">
                          <User className="h-4 w-4" />
                        </div>
                      )}
                    </div>
                  );
                })}

                {/* Optimistic User Turn + Gemini Loading Indicator */}
                {pendingUserMessage && (
                  <>
                    <div className="flex justify-end gap-3">
                      <div className="max-w-[82%] rounded-2xl rounded-tr-sm border border-accent-purple/35 bg-accent-purple/15 px-4 py-3 text-[13px] text-slate-100">
                        <div className="mb-1.5 flex items-center justify-between gap-3 text-[10px] text-slate-400">
                          <span className="font-medium uppercase tracking-wider">You</span>
                          <span className="quant-mono text-slate-500">Sending…</span>
                        </div>
                        <p className="whitespace-pre-wrap leading-relaxed text-slate-100">
                          {pendingUserMessage.content}
                        </p>
                      </div>
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-accent-purple/35 bg-accent-purple/15 text-purple-200">
                        <User className="h-4 w-4" />
                      </div>
                    </div>

                    <div className="flex justify-start gap-3">
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-accent-cyan/30 bg-accent-cyan/10 text-accent-cyan-bright">
                        <Bot className="h-4 w-4" />
                      </div>
                      <div
                        role="status"
                        aria-live="polite"
                        className="inline-flex items-center gap-2.5 rounded-2xl rounded-tl-sm border border-border-subtle/80 bg-obsidian-900/80 px-4 py-3 text-xs text-slate-300"
                      >
                        <Loader2 className="h-4 w-4 animate-spin text-accent-cyan-bright" />
                        <span>Analyzing verified historical data with Gemini…</span>
                      </div>
                    </div>
                  </>
                )}

                <div ref={messagesEndRef} />
              </div>
            )}
          </div>

          {/* Error Banner */}
          {errorBanner && (
            <div className="border-t border-signal-negative/30 bg-signal-negative/10 px-4 py-2.5 sm:px-6">
              <div
                role="alert"
                className="mx-auto flex max-w-3xl items-start justify-between gap-3 text-xs text-red-200"
              >
                <div className="flex items-start gap-2">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-signal-negative" />
                  <span>{errorBanner}</span>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  {backendOffline && (
                    <button
                      type="button"
                      onClick={() => loadWorkspace({ restoreSavedThread: true })}
                      className="rounded border border-red-400/40 bg-obsidian-950/60 px-2 py-0.5 text-[11px] font-medium text-red-100 hover:bg-obsidian-900"
                    >
                      Retry
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setErrorBanner(null)}
                    className="rounded p-0.5 text-red-300 hover:text-white"
                    aria-label="Dismiss error"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Bottom Composer */}
          <form
            onSubmit={handleFormSubmit}
            className="shrink-0 border-t border-border-subtle/80 bg-obsidian-900/60 px-3.5 py-3 sm:px-6 sm:py-3.5"
          >
            <div className="mx-auto max-w-3xl">
              <div className="flex items-end gap-2.5 rounded-xl border border-border-subtle bg-obsidian-950/90 px-3 py-2 focus-within:border-accent-purple/70">
                <textarea
                  ref={textareaRef}
                  rows={1}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={handleKeyDown}
                  maxLength={MAX_MESSAGE_LENGTH}
                  disabled={isSending || isAssistantUnavailable}
                  placeholder={
                    backendOffline
                      ? 'Backend is offline — start FastAPI to ask questions…'
                      : isGeminiMisconfigured
                        ? 'Configure GEMINI_API_KEY in backend/.env to enable chat…'
                        : 'Ask about a historical signal, strategy performance, or market regime…'
                  }
                  aria-label="Research question"
                  className="assistant-scrollbar max-h-38 min-h-[28px] flex-1 resize-none overflow-y-auto bg-transparent py-1 pr-1 text-xs leading-relaxed text-slate-100 placeholder:text-slate-500 focus:outline-none disabled:cursor-not-allowed disabled:opacity-60"
                />

                <button
                  type="submit"
                  disabled={isSending || !draft.trim() || isAssistantUnavailable}
                  aria-label="Send message"
                  className="inline-flex h-8.5 shrink-0 items-center gap-1.5 rounded-lg bg-accent-purple px-3.5 text-xs font-semibold text-white transition-colors hover:bg-accent-purple-hover disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {isSending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <SendHorizontal className="h-3.5 w-3.5" />
                  )}
                  <span className="hidden sm:inline">{isSending ? 'Sending' : 'Send'}</span>
                </button>
              </div>

              <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 px-1 text-[10px] text-slate-500">
                <span>
                  Enter to send · Shift+Enter for new line · Historical research only, not financial
                  advice.
                </span>
                {draft.length > 3200 && (
                  <span className="quant-mono text-slate-400">
                    {draft.length}/{MAX_MESSAGE_LENGTH}
                  </span>
                )}
              </div>
            </div>
          </form>
        </section>
      </div>
    </div>
  );
}
