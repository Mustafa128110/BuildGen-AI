import { ArrowUp, DraftingCompass, Sparkles } from "lucide-react";
import { useEffect, useRef } from "react";
import { PlanDrawing, planViewBox } from "@/features/plan-revisions/studio-api";
import { roomBounds, type PlanGeometry } from "@/shared/contracts/plan-geometry";
import { useDesignStudio } from "./use-design-studio";
import "./design-studio.css";

const example = "I'd like two bedrooms, a bathroom, an open kitchen and living room, and a small patio.";
const labels: Record<string, string> = { bedroom: "Bedroom", bath: "Bathroom", living: "Living room", kitchen: "Kitchen", terrace: "Patio" };

function DesignPlan({ geometry }: { geometry: PlanGeometry }) {
  const viewBox = planViewBox(geometry);
  return <svg role="img" aria-label="Your floor plan" viewBox={viewBox.join(" ")}>
    <PlanDrawing geometry={geometry} overlay={<g fill="#24362d" textAnchor="middle" dominantBaseline="middle" pointerEvents="none">
      {geometry.rooms.map(room => {
        const { left, right, bottom, top } = roomBounds(room);
        const label = labels[room.type] ?? room.type;
        const fontSize = Math.min(viewBox[2] / 46, (right - left) / (label.length * 0.66), (top - bottom) / 3);
        return <text key={room.id} x={(left + right) / 2} y={-(top + bottom) / 2} fontSize={fontSize}>{label}</text>;
      })}
    </g>} />
  </svg>;
}

export default function DesignStudio() {
  const { messages, input, setInput, ready, candidate, savedId, status, error, send, generate, save } = useDesignStudio();
  const chat = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (chat.current) chat.current.scrollTop = chat.current.scrollHeight;
  }, [messages, status, ready, error]);

  return <main className="design-studio">
    <header className="design-header">
      <div><h1>Floor plan studio</h1><span>{candidate && (savedId ? "Saved" : "Draft")}</span></div>
      <nav aria-label="Floor plan navigation">
        <a href="/plans">Saved plans</a>
        {candidate && (savedId
          ? <a className="design-primary" href={`/studio?plan=${encodeURIComponent(candidate.planId)}`}>Open in Studio</a>
          : <button type="button" className="design-primary" onClick={() => void save()} disabled={status !== null}>
            {status === "saving" ? "Saving…" : "Save plan"}
          </button>)}
      </nav>
    </header>
    <div className="design-workspace">
      <section className="design-canvas" aria-label="Floor plan canvas" aria-busy={status === "generating"}>
        {candidate ? <DesignPlan geometry={candidate.geometry} />
          : <div className="design-empty">
            <DraftingCompass aria-hidden="true" size={28} strokeWidth={1.5} />
            <h2>{status === "generating" ? "Drawing your floor plan…" : "Your floor plan will appear here"}</h2>
          </div>}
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
          {(status === "chat" || status === "generating") && <p role="status" className="design-pending">
            {status === "chat" ? "Thinking…" : "Drawing your layout…"}
          </p>}
          {error && <p role="alert" className="design-error">{error}</p>}
        </div>
        <div className="design-composer">
          {ready && <button className="design-primary design-generate" type="button" disabled={status !== null} onClick={() => void generate()}>
            <Sparkles aria-hidden="true" size={16} /> {candidate ? "Update floor plan" : "Generate floor plan"}
          </button>}
          <form onSubmit={event => { event.preventDefault(); void send(); }}>
            <label className="design-screen-reader" htmlFor="design-input">Message the design assistant</label>
            <textarea id="design-input" placeholder={candidate ? "What would you like to change?" : "Describe what you’d like…"}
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
