import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { ChatMessage } from "../api";

const QUICK = [
  { label: "Ready to code", text: "I think I have a plan, and I'm ready to start coding." },
  { label: "Hint", text: "Could I get a small hint?" },
  { label: "Done with part", text: "I think this part is done. Can we move on?" },
];

export default function Chat(props: {
  messages: ChatMessage[];
  streamingText: string | null;
  busy: boolean;
  disabled: boolean;
  onSend: (text: string) => void;
  placeholder?: string;
  quick?: boolean;
  title?: string;
}) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [props.messages, props.streamingText]);

  function send(text: string) {
    if (!text.trim() || props.busy || props.disabled) return;
    props.onSend(text.trim());
    setDraft("");
  }

  return (
    <div className="chat">
      {props.title && <div className="chat-title">{props.title}</div>}
      <div className="messages">
        {props.messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            {m.role === "assistant" ? <Markdown>{m.display}</Markdown> : m.display}
          </div>
        ))}
        {props.streamingText !== null && (
          <div className="msg assistant">
            {props.streamingText ? <Markdown>{props.streamingText}</Markdown> : <span className="typing">…</span>}
          </div>
        )}
        <div ref={endRef} />
      </div>
      {!props.disabled && props.quick !== false && (
        <div className="quick">
          {QUICK.map((q) => (
            <button key={q.label} className="ghost small" disabled={props.busy} onClick={() => send(q.text)}>
              {q.label}
            </button>
          ))}
        </div>
      )}
      <div className="composer">
        <textarea
          value={draft}
          placeholder={
            props.disabled
              ? "Interview over"
              : (props.placeholder ?? "Talk to your interviewer… (Enter to send, Shift+Enter for newline)")
          }
          disabled={props.disabled}
          rows={2}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(draft);
            }
          }}
        />
        <button disabled={props.busy || props.disabled || !draft.trim()} onClick={() => send(draft)}>
          Send
        </button>
      </div>
    </div>
  );
}
