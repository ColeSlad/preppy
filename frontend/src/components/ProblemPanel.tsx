import Markdown from "react-markdown";
import { VisiblePart } from "../api";

export default function ProblemPanel({ parts, partCount }: { parts: VisiblePart[]; partCount: number }) {
  return (
    <div className="problem">
      {parts.map((p) => (
        <section key={p.index} className={p.index === parts.length - 1 ? "part current" : "part"}>
          <h4>Part {p.index + 1}</h4>
          <Markdown>{p.prompt}</Markdown>
          {p.constraints && (
            <>
              <h5>Constraints</h5>
              <Markdown>{p.constraints}</Markdown>
            </>
          )}
          {p.examples && (
            <>
              <h5>Examples</h5>
              <Markdown>{p.examples}</Markdown>
            </>
          )}
        </section>
      ))}
      {parts.length < partCount && (
        <p className="muted locked">
          {partCount - parts.length} more part{partCount - parts.length > 1 ? "s" : ""}, revealed as you go
        </p>
      )}
    </div>
  );
}
