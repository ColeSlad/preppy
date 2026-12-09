import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { Link, useParams } from "react-router-dom";
import { api, Feedback, SessionState } from "../api";

const LABELS = ["", "Strong no hire", "Lean no hire", "Lean hire", "Strong hire"];

export default function FeedbackPage() {
  const id = Number(useParams().id);
  const [session, setSession] = useState<SessionState | null>(null);
  const [fb, setFb] = useState<Feedback | null>(null);
  const [error, setError] = useState<string | null>(null);
  const requested = useRef(false);

  useEffect(() => {
    api
      .session(id)
      .then((s) => {
        setSession(s);
        if (s.feedback) setFb(s.feedback);
        else if (!requested.current) {
          requested.current = true;
          api.feedback(id).then(setFb).catch((e) => setError(e.message));
        }
      })
      .catch((e) => setError(e.message));
  }, [id]);

  if (error) return <main className="feedback error">{error}</main>;
  if (!session || !fb) return <main className="feedback loading">Writing your feedback…</main>;

  return (
    <main className="feedback">
      <section className="card score">
        <div className={`big s${fb.overall_score}`}>{fb.overall_score}/4</div>
        <div>
          <h2>{LABELS[fb.overall_score] ?? ""}</h2>
          <p>{fb.verdict}</p>
          <p className="muted">
            {session.question.title} · {fb.parts_completed}/{session.question.part_count} parts completed
          </p>
        </div>
      </section>

      <section className="card">
        <p>{fb.summary}</p>
        <div className="categories">
          {fb.categories.map((c) => (
            <div key={c.name} className="category">
              <div className="cat-head">
                <strong>{c.name}</strong>
                <span className={`pill s${c.score}`}>{c.score}/4</span>
              </div>
              <p className="muted">{c.evidence}</p>
            </div>
          ))}
        </div>
      </section>

      <div className="two">
        <section className="card">
          <h3>Strengths</h3>
          <ul>{fb.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </section>
        <section className="card">
          <h3>Work on next</h3>
          <ol>{fb.improvements.map((s, i) => <li key={i}>{s}</li>)}</ol>
        </section>
      </div>

      <section className="card">
        <h3>Transcript</h3>
        <div className="messages transcript">
          {session.transcript.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {m.role === "assistant" ? <Markdown>{m.display}</Markdown> : m.display}
            </div>
          ))}
        </div>
        <h3>Final code</h3>
        <pre className="code">{session.code}</pre>
      </section>
      <Link to="/">← Back to questions</Link>
    </main>
  );
}
