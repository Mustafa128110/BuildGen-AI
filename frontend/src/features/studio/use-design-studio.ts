import { useRef, useState } from "react";
import { planClient, planRequest } from "@/features/plan-revisions/client";
import { requestCandidate, type Candidate } from "@/features/plan-revisions/studio-api";
import { isBriefVersion, isRecord, type StructuredBrief } from "@/shared/contracts/brief";

interface Message {
  role: "user" | "assistant";
  content: string;
}

interface DesignWorkspace {
  projectId: string;
  planId: string;
  headId: string | null;
}

interface GenerationAttempt {
  draft: StructuredBrief;
  confirmationId: string;
  requestId: string;
  briefVersionId?: string;
}

const greeting: Message = {
  role: "assistant",
  content: "What would you like your floor plan to include? You can start with the rooms you need. If you’re unsure about the size, I can suggest a starting point.",
};

const generateIntent = /^(?:yes[, ]+)?(?:please\s+)?(?:go ahead|generate(?: (?:it|the (?:plan|layout)))?|(?:draw|build|create) (?:it|the (?:plan|layout))|(?:looks good|sounds good))\s*[.!]?$/i;

export function useDesignStudio() {
  const [messages, setMessages] = useState<Message[]>([greeting]);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState<StructuredBrief | null>(null);
  const [ready, setReady] = useState(false);
  const [candidate, setCandidate] = useState<Candidate>();
  const [savedId, setSavedId] = useState<string>();
  const [status, setStatus] = useState<"chat" | "generating" | "saving" | null>(null);
  const [error, setError] = useState("");
  const workspace = useRef<DesignWorkspace>(null);
  const attempt = useRef<GenerationAttempt>(null);
  const busy = useRef(false);

  function start(action: NonNullable<typeof status>) {
    if (busy.current) return false;
    busy.current = true;
    setError("");
    setStatus(action);
    return true;
  }

  function finish() {
    busy.current = false;
    setStatus(null);
  }

  async function generate(confirmation?: string) {
    if (!ready || !draft || !start("generating")) return;
    if (confirmation) {
      setInput("");
      setMessages([...messages, { role: "user", content: confirmation }]);
    }
    try {
      if (!workspace.current) {
        const project = await planClient.createProject(draft.name);
        workspace.current = { projectId: project.id, planId: project.plans[0].id, headId: null };
      }
      const { projectId, planId, headId } = workspace.current;
      const pending = attempt.current?.draft === draft ? attempt.current : {
        draft, confirmationId: crypto.randomUUID(), requestId: crypto.randomUUID(),
      };
      attempt.current = pending;
      pending.briefVersionId ??= (await planClient.confirmBrief(projectId, { ...draft, confirmationId: pending.confirmationId })).id;
      const generated = await requestCandidate(projectId, planId, {
        requestId: pending.requestId, briefVersionId: pending.briefVersionId, baseRevisionId: headId,
      });
      setCandidate(generated);
      setSavedId(undefined);
      setReady(false);
      setMessages(previous => [...previous, { role: "assistant", content: generated.method === "retrieved"
        ? "I found a matching layout to start from. Take a look, or tell me what you’d like to change."
        : "Your draft is on the canvas. You can save it or tell me what you’d like to change." }]);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "I couldn’t draw that layout. Try generating it again.");
    } finally {
      finish();
    }
  }

  async function send(text = input) {
    const content = text.trim();
    if (!content) return;
    if (ready && generateIntent.test(content)) return generate(content);
    if (!start("chat")) return;
    const conversation: Message[] = [...messages, { role: "user", content }];
    setMessages(conversation);
    setInput("");
    try {
      const result = await planRequest<unknown>("design-chat", { messages: conversation.slice(-17), draft }, undefined, 250_000);
      if (!isRecord(result) || typeof result.reply !== "string" || !result.reply.trim()) {
        throw new Error("I couldn’t read the assistant’s reply. Try sending your message again.");
      }
      if (result.brief !== undefined && result.brief !== null) {
        const version = { id: crypto.randomUUID(), brief: result.brief, confirmedAt: new Date().toISOString() };
        if (!isBriefVersion(version) || version.brief.schemaVersion !== 1) {
          throw new Error("I couldn’t prepare the design brief. Try describing that change again.");
        }
        setDraft(version.brief);
        attempt.current = null;
        setReady(true);
      } else {
        setReady(false);
      }
      setMessages([...conversation, { role: "assistant", content: result.reply }]);
    } catch (cause) {
      setMessages(messages);
      setInput(content);
      setError(cause instanceof Error ? cause.message : "I couldn’t send that message. Try again.");
    } finally {
      finish();
    }
  }

  async function save() {
    const target = workspace.current;
    if (!target || !candidate || savedId || !start("saving")) return;
    try {
      const revision = await planClient.save(target.planId, {
        candidateId: candidate.candidateId, baseRevisionId: candidate.baseRevisionId,
        briefVersionId: candidate.briefVersionId, geometry: candidate.geometry,
      });
      target.headId = revision.id;
      setSavedId(revision.id);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "I couldn’t save that draft. Try saving it again.");
    } finally {
      finish();
    }
  }

  return { messages, input, setInput, ready, candidate, savedId, status, error, send, generate, save };
}
