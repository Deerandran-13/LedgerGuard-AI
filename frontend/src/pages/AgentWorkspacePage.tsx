import { useCallback, useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  Languages,
  MessageSquare,
  Mic,
  Send,
  ShieldCheck,
  Smartphone,
  Square,
  Upload,
} from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { AgentConversation, WhatsAppStatus } from "../types";
import { formatDateTime } from "../utils/format";

export function AgentWorkspacePage({
  userRole = "VIEWER",
  onOpenReconciliation,
}: {
  userRole?: string;
  onOpenReconciliation: (reconciliationId: string) => void;
}) {
  const canIntake = ["ADMIN", "FINANCE_MANAGER", "ACCOUNTANT"].includes(userRole.toUpperCase());
  const [conversations, setConversations] = useState<AgentConversation[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [waStatus, setWaStatus] = useState<WhatsAppStatus | null>(null);
  const [language, setLanguage] = useState<"en" | "ta" | "auto">("auto");
  const [channel, setChannel] = useState<"web_text" | "whatsapp">("web_text");
  const [textInput, setTextInput] = useState("");
  const [audioFile, setAudioFile] = useState<File | null>(null);
  const [transcriptHint, setTranscriptHint] = useState("");
  const [recording, setRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const audioInputRef = useRef<HTMLInputElement | null>(null);
  const timerRef = useRef<number | null>(null);
  const [clarAnswers, setClarAnswers] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [convs, wa] = await Promise.all([
        api.getAgentConversations(),
        api.getWhatsAppStatus(),
      ]);
      setConversations(convs);
      setWaStatus(wa);
      if (convs.length > 0 && !selectedId) {
        setSelectedId(convs[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load multi-channel agent");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const selected = conversations.find((c) => c.id === selectedId) ?? conversations[0] ?? null;

  async function handleTextSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!textInput.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const conv = await api.submitAgentText({
        text: textInput,
        channel,
        preferred_language: language,
      });
      setTextInput("");
      setSelectedId(conv.id);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Text intake failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleVoiceSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!audioFile) {
      audioInputRef.current?.click();
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const conv = await api.submitAgentVoice(
        audioFile,
        language,
        transcriptHint.trim() || undefined
      );
      setAudioFile(null);
      if (audioInputRef.current) {
        audioInputRef.current.value = "";
      }
      setTranscriptHint("");
      setSelectedId(conv.id);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Voice intake failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStartRecording() {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("Live microphone recording is not supported in this browser. Upload an audio file instead.");
      return;
    }
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      audioChunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        if (timerRef.current !== null) {
          window.clearInterval(timerRef.current);
          timerRef.current = null;
        }
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        const recordedFile = new File([blob], "mic_recording.webm", {
          type: recorder.mimeType || "audio/webm",
        });
        setSubmitting(true);
        try {
          const conv = await api.submitAgentVoice(
            recordedFile,
            language,
            transcriptHint.trim() || undefined
          );
          setTranscriptHint("");
          setSelectedId(conv.id);
          await loadWorkspace();
        } catch (err) {
          setError(err instanceof Error ? err.message : "Voice transcription failed");
        } finally {
          setSubmitting(false);
        }
      };
      recorder.start();
      mediaRecorderRef.current = recorder;
      setRecording(true);
      setRecordingSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordingSeconds((s) => s + 1);
      }, 1000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Microphone access denied");
    }
  }

  function handleStopRecording() {
    setRecording(false);
    mediaRecorderRef.current?.stop();
  }

  async function handleAnswerClarification(clarificationId: string) {
    const ans = (clarAnswers[clarificationId] ?? "").trim();
    if (!ans) return;
    setSubmitting(true);
    setError(null);
    try {
      const conv = await api.answerClarification(clarificationId, ans, language);
      setClarAnswers((prev) => ({ ...prev, [clarificationId]: "" }));
      setSelectedId(conv.id);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Clarification submission failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Multi-Channel Agent Intake (Text, Voice &amp; WhatsApp)
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Tamil &amp; English intake with clarification prompts, outgoing Guard validation, and human-gated reconciliation.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <Languages className="h-4 w-4 text-blue-600" />
          <select
            aria-label="Preferred language"
            value={language}
            onChange={(e) => setLanguage(e.target.value as "en" | "ta" | "auto")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700"
          >
            <option value="auto">Auto Detect (EN / தமிழ்)</option>
            <option value="en">English (EN)</option>
            <option value="ta">Tamil (தமிழ்)</option>
          </select>
        </div>
      </div>

      {waStatus && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs">
          <div className="flex items-center gap-2">
            <Smartphone className="h-4 w-4 text-blue-600" />
            <span>
              <strong>WhatsApp Cloud API ({waStatus.api_version}):</strong>{" "}
              {waStatus.configured ? (
                <span className="text-emerald-700 font-semibold">Production Connected</span>
              ) : (
                <span className="text-amber-700 font-semibold">
                  Not Configured (Local Mock/Simulation Mode — missing {waStatus.missing_env_vars.join(", ")})
                </span>
              )}
            </span>
          </div>
          <span className="text-slate-500">
            Webhook Verify: {waStatus.webhook_verify_configured ? "Ready" : "Unset"} • HMAC Signature:{" "}
            {waStatus.signature_verification_configured ? "Ready" : "Unset"}
          </span>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={loadWorkspace} />}

      {canIntake && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleTextSubmit}
            className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-blue-600" />
                <h3 className="text-sm font-semibold text-slate-900">Text / WhatsApp Message Intake</h3>
              </div>
              <select
                aria-label="Intake channel"
                value={channel}
                onChange={(e) => setChannel(e.target.value as "web_text" | "whatsapp")}
                className="rounded border border-slate-300 px-2 py-1 text-xs"
              >
                <option value="web_text">Web Text</option>
                <option value="whatsapp">WhatsApp Channel</option>
              </select>
            </div>
            <textarea
              rows={3}
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder="Paste English or Tamil invoice/PO message (e.g. Invoice INV-101 PO-10 GSTIN 27AABCB1234F1Z5 Qty 10 Price 1000 Total 11800)..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
            />
            <button
              type="submit"
              disabled={submitting || !textInput.trim()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              {submitting ? "Processing..." : "Process Message"}
            </button>
          </form>

          <form
            onSubmit={handleVoiceSubmit}
            className="rounded-xl border border-slate-200 bg-white p-5 space-y-3"
          >
            <div className="flex items-center gap-2">
              <Mic className="h-4 w-4 text-cyan-600" />
              <h3 className="text-sm font-semibold text-slate-900">Voice / Audio Recording Intake</h3>
            </div>
            <input
              ref={audioInputRef}
              type="file"
              accept=".wav,.mp3,.ogg,.m4a,.webm,audio/*"
              onChange={(e) => setAudioFile(e.target.files?.[0] ?? null)}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => audioInputRef.current?.click()}
              className="flex w-full items-center justify-between rounded-lg border border-dashed border-slate-300 bg-slate-50 px-3 py-2 text-left text-xs text-slate-700 hover:border-cyan-500 hover:bg-cyan-50/40"
            >
              <span className="inline-flex items-center gap-2 truncate">
                <Upload className="h-3.5 w-3.5 shrink-0 text-cyan-600" />
                {audioFile ? audioFile.name : "Choose audio file (.wav, .mp3, .ogg, .m4a, .webm)"}
              </span>
              <span className="shrink-0 font-medium text-cyan-700">
                {audioFile ? "Change" : "Browse"}
              </span>
            </button>
            <input
              type="text"
              value={transcriptHint}
              onChange={(e) => setTranscriptHint(e.target.value)}
              placeholder="Optional verified transcript override for local testing"
              className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
            />
            <div className="flex flex-wrap items-center gap-2">
              {!recording ? (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleStartRecording}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                >
                  <Mic className="h-3.5 w-3.5" />
                  Record Mic
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleStopRecording}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  <Square className="h-3.5 w-3.5" />
                  Stop &amp; Transcribe ({recordingSeconds}s)
                </button>
              )}
              <button
                type="submit"
                disabled={submitting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-cyan-700 disabled:opacity-50"
              >
                <Upload className="h-3.5 w-3.5" />
                {submitting
                  ? "Transcribing..."
                  : audioFile
                    ? "Upload & Transcribe Audio"
                    : "Select & Upload Audio"}
              </button>
            </div>
          </form>
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading multi-channel conversations..." />
      ) : conversations.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white py-12 text-center text-sm text-slate-400">
          No multi-channel conversations recorded yet.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
            {conversations.map((conv) => (
              <button
                key={conv.id}
                type="button"
                onClick={() => setSelectedId(conv.id)}
                className={`w-full text-left px-4 py-3 ${
                  selected?.id === conv.id ? "bg-blue-50" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold uppercase text-slate-800">{conv.channel}</span>
                  <StatusBadge value={conv.status} />
                </div>
                <p className="mt-1 text-[11px] text-slate-500">
                  Lang: {conv.preferred_language.toUpperCase()} • {formatDateTime(conv.created_at)}
                </p>
              </button>
            ))}
          </div>

          {selected && (
            <div className="lg:col-span-2 space-y-4">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5 rounded-xl border border-slate-200 bg-white p-3 text-[11px]">
                <div>
                  <span className="text-slate-400 block">1. Channel &amp; Lang</span>
                  <strong className="text-slate-800 uppercase">
                    {selected.channel} ({selected.preferred_language})
                  </strong>
                </div>
                <div>
                  <span className="text-slate-400 block">2. Extracted Invoice</span>
                  <strong className="text-slate-800">
                    {selected.normalized_payload?.invoice_number ??
                      selected.normalized_payload?.invoice?.invoice_number ??
                      "Pending"}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-400 block">3. Clarification</span>
                  <strong className="text-slate-800">
                    {selected.clarifications.some((c) => c.status === "pending")
                      ? "Required"
                      : "None Needed"}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-400 block">4. Guard</span>
                  <strong className="text-emerald-700">
                    {selected.last_guard_decision?.safe ? "SAFE" : "CHECK"}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-400 block">5. Human Approval</span>
                  <strong className="text-slate-800">
                    {selected.linked_reconciliation_id ? "Linked" : "Pending Rules"}
                  </strong>
                </div>
              </div>

              {selected.last_guard_decision && (
                <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-700" />
                    <span>
                      <strong>Outgoing Guard:</strong> {selected.last_guard_decision.adapter} —{" "}
                      {selected.last_guard_decision.safe ? "SAFE" : "BLOCKED"}
                    </span>
                  </div>
                  {selected.linked_reconciliation_id && (
                    <button
                      type="button"
                      onClick={() => onOpenReconciliation(selected.linked_reconciliation_id!)}
                      className="rounded bg-white px-2.5 py-1 font-medium text-blue-700 border border-blue-200"
                    >
                      Open Reconciliation
                    </button>
                  )}
                </div>
              )}

              {selected.clarifications.filter((c) => c.status === "pending").length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 space-y-3">
                  <h4 className="text-xs font-semibold uppercase text-amber-900">
                    Pending Clarification Questions (Never Guess)
                  </h4>
                  {selected.clarifications
                    .filter((c) => c.status === "pending")
                    .map((c) => (
                      <div key={c.id} className="space-y-2 text-xs">
                        <p className="font-medium text-slate-900">{c.question_sent}</p>
                        {canIntake && (
                          <div className="flex gap-2">
                            <input
                              type="text"
                              value={clarAnswers[c.id] ?? ""}
                              onChange={(e) =>
                                setClarAnswers((prev) => ({ ...prev, [c.id]: e.target.value }))
                              }
                              placeholder={`Enter ${c.field_name}...`}
                              className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs"
                            />
                            <button
                              type="button"
                              onClick={() => handleAnswerClarification(c.id)}
                              className="inline-flex items-center gap-1 rounded bg-slate-900 px-3 py-1 text-white"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              Submit
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                </div>
              )}

              <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-2">
                <h4 className="text-xs font-semibold uppercase text-slate-500">
                  Conversation &amp; Normalized Fields
                </h4>
                <div className="space-y-2 max-h-60 overflow-y-auto">
                  {selected.messages.map((m) => (
                    <div
                      key={m.id}
                      className={`rounded-lg p-2.5 text-xs ${
                        m.direction === "inbound"
                          ? "bg-slate-100 text-slate-800"
                          : "bg-blue-50 text-blue-950 border border-blue-100"
                      }`}
                    >
                      <div className="font-semibold uppercase text-[10px] text-slate-500">
                        {m.direction} • {m.input_format} ({m.language})
                      </div>
                      <p className="mt-1">{m.raw_text || m.transcript || m.media_filename}</p>
                    </div>
                  ))}
                </div>
                <pre className="mt-2 max-h-40 overflow-auto rounded bg-slate-900 p-3 text-[11px] text-slate-100">
                  {JSON.stringify(selected.normalized_payload, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
