import { useEffect, useState } from "react";
import { Stage } from "../api";

const STAGES: { key: Stage; label: string }[] = [
  { key: "clarify", label: "Clarify" },
  { key: "design", label: "Design" },
  { key: "implement", label: "Implement" },
  { key: "test", label: "Test" },
];

function useElapsed(startedAt: number, endedAt: number | null) {
  const [now, setNow] = useState(Date.now() / 1000);
  useEffect(() => {
    if (endedAt) return;
    const t = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => clearInterval(t);
  }, [endedAt]);
  const secs = Math.max(0, Math.floor((endedAt ?? now) - startedAt));
  return `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
}

export default function StageBar(props: {
  title: string;
  company: string;
  stage: Stage;
  part: number;
  partCount: number;
  startedAt: number;
  endedAt: number | null;
}) {
  const elapsed = useElapsed(props.startedAt, props.endedAt);
  const current = STAGES.findIndex((s) => s.key === props.stage);
  return (
    <div className="stagebar">
      <div className="stagebar-title">
        <strong>{props.title}</strong> <span className="muted">· {props.company}</span>
      </div>
      <div className="stages">
        <span className="pill">
          Part {props.part + 1}/{props.partCount}
        </span>
        {props.stage === "done" ? (
          <span className="stage active">Interview over</span>
        ) : (
          STAGES.map((s, i) => (
            <span key={s.key} className={`stage ${i === current ? "active" : i < current ? "past" : ""}`}>
              {s.label}
            </span>
          ))
        )}
      </div>
      <div className="timer">{elapsed}</div>
    </div>
  );
}
