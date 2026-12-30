import { useRef, useState } from "react";
import { planClient, planRequest } from "@/features/plan-revisions/client";
import { stageUnconfirmedBrief } from "@/features/requirements/draft-handoff";
import { isRecord, isStructuredBrief, requirementsLink, type StructuredBrief } from "@/shared/contracts/brief";

interface Message {
  role: "user" | "assistant";
  content: string;
}

const greeting: Message = {
  role: "assistant",
  content: "What would you like your floor plan to include? You can start with the rooms you need. If you’re unsure about the size, I can suggest a starting point.",
};

export function useDesignStudio(accountId: string) {
  const [messages, setMessages] = useState<Message[]>([greeting]);
  const [input, setInput] = useState("");
  const [draft, setDraft] = useState<StructuredBrief | null>(null);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState<"chat" | "handoff" | null>(null);
  const [error, setError] = useState("");
  const projectId = useRef<string>(null);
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

  async function send(text = input) {
    const content = text.trim();
    if (!content || !start("chat")) return;
    const conversation: Message[] = [...messages, { role: "user", content }];
    setMessages(conversation);
    setInput("");
    try {
      const result = await planRequest<unknown>("design-chat", { messages: conversation.slice(-17), draft }, undefined, 250_000);
      if (!isRecord(result) || typeof result.reply !== "string" || !result.reply.trim()) {
        throw new Error("I couldn’t read the assistant’s reply. Try sending your message again.");
      }
      if (result.brief != null) {
        if (!isStructuredBrief(result.brief)) {
          throw new Error("I couldn’t prepare the design brief. Try describing that change again.");
        }
        setDraft(result.brief);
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

  async function openRequirements() {
    if (!ready || !draft || !start("handoff")) return;
    try {
      const id = projectId.current ?? (await planClient.createProject(draft.name)).id;
      projectId.current = id;
      if (!stageUnconfirmedBrief({ accountId, projectId: id }, draft)) {
        throw new Error("Draft storage is unavailable. Keep this tab open and try again, or enter the brief in Saved plans.");
      }
      window.location.assign(requirementsLink(id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "I couldn’t open the brief in Requirements. Try again.");
    } finally {
      finish();
    }
  }

  return { messages, input, setInput, ready, draft, status, error, send, openRequirements };
}
