import { ArrowUp, DraftingCompass, Sparkles } from "lucide-react";
import { useEffect, useRef } from "react";
import { useDesignStudio } from "./use-design-studio";
import "./design-studio.css";

const example = "I'd like two bedrooms, a bathroom, an open kitchen and living room, and a small patio.";

export default function DesignStudio({ accountId }: { accountId: string }) {
  const { messages, input, setInput, ready, draft, status, error, send, openRequirements } = useDesignStudio(accountId);
  const chat = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (chat.current) chat.current.scrollTop = chat.current.scrollHeight;
  }, [messages, status, ready, error]);

  return <main className="design-studio">
    <header className="design-header">
      <div><h1>Floor plan studio</h1></div>
      <nav aria-label="Floor plan navigation">
        <a href="/plans">Saved plans</a>
      </nav>
    </header>
    <div className="design-workspace">
      <section className="design-canvas" aria-label="Brief preview">
        <div className="design-empty">
          <DraftingCompass aria-hidden="true" size={28} strokeWidth={1.5} />
          <h2>{ready && draft ? draft.name : "Draft your requirements"}</h2>
          <p>{ready && draft
            ? "Resume the draft in Requirements to review and confirm it."
            : "Use the assistant or enter a structured brief from Saved plans."}</p>
        </div>
      </section>
      <aside className="design-chat" aria-labelledby="design-chat-heading">
        <header className="design-chat-header"><Sparkles aria-hidden="true" size={18} /><h2 id="design-chat-heading">Design assistant</h2></header>
        <div className="design-messages" role="log" aria-label="Conversation" ref={chat}>
          {messages.map(({ role, content }, index) => <p className={`design-message design-${role}`} key={index}>
            <span className="design-screen-reader">{role === "assistant" ? "Design assistant: " : "You: "}</span>{content}
          </p>)}
          {messages.length === 1 && <button type="button" className="design-example" onClick={() => void send(example)} disabled={status !== null}>
            Try a two-bedroom home
          </button>}
          {status === "chat" && <p role="status" className="design-pending">Thinking…</p>}
          {error && <p role="alert" className="design-error">{error}</p>}
        </div>
        <div className="design-composer">
          {ready && <button className="design-primary design-generate" type="button" disabled={status !== null} onClick={() => void openRequirements()}>
            {status === "handoff" ? "Opening Requirements…" : "Open brief in Requirements"}
          </button>}
          <form onSubmit={event => { event.preventDefault(); void send(); }}>
            <label className="design-screen-reader" htmlFor="design-input">Message the design assistant</label>
            <textarea id="design-input" placeholder="Describe what you’d like…"
              rows={2} maxLength={2000} value={input} onChange={event => setInput(event.target.value)}
              onKeyDown={event => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void send();
                }
              }} />
            <button className="design-send" type="submit" aria-label="Send message" disabled={!input.trim() || status !== null}>
              <ArrowUp aria-hidden="true" size={19} />
            </button>
          </form>
        </div>
      </aside>
    </div>
  </main>;
}
