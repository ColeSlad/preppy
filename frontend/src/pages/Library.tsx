import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, QuestionSummary, SessionSummary } from "../api";

export default function Library() {
  const [questions, setQuestions] = useState<QuestionSummary[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [aiAssist, setAiAssist] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [company, setCompany] = useState("");
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const navigate = useNavigate();

  const refresh = () => {
    api.questions().then(setQuestions).catch((e) => setError(e.message));
    api.sessions().then(setSessions).catch(() => {});
  };
  useEffect(refresh, []);

  async function doImport() {
    const form = new FormData();
    if (file) form.append("file", file);
    else if (text.trim()) form.append("text", text);
    else return;
    if (company.trim()) form.append("company", company.trim());
    setImporting(true);
    setError(null);
    try {
      await api.importQuestions(form);
      setFile(null);
      setText("");
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setImporting(false);
    }
  }

  async function start(qid: number) {
    const s = await api.createSession(qid, aiAssist);
    navigate(`/interview/${s.id}`);
  }

  async function remove(q: QuestionSummary) {
    if (!window.confirm(`Delete "${q.title}" and its interview history?`)) return;
    await api.deleteQuestion(q.id);
    refresh();
  }

  const byCompany = questions.reduce<Record<string, QuestionSummary[]>>((acc, q) => {
    (acc[q.company] ??= []).push(q);
    return acc;
  }, {});

  return (
    <main className="library">
      <section className="card import">
        <h2>Import questions</h2>
        <p className="muted">
          Drop a PDF, .md or .txt of sample questions, or paste them in. They're split into parts with
          hidden tests and interviewer notes.
        </p>
        <label
          className={`dropzone ${dragging ? "dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            setFile(e.dataTransfer.files[0] ?? null);
          }}
        >
          <input
            type="file"
            accept=".pdf,.md,.txt,.markdown"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            hidden
          />
          {file ? <strong>{file.name}</strong> : <span>Drop a file here or click to choose</span>}
        </label>
        {!file && (
          <textarea
            placeholder="…or paste question text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={5}
          />
        )}
        <div className="row">
          <input placeholder="Company (optional)" value={company} onChange={(e) => setCompany(e.target.value)} />
          {file && (
            <button className="ghost" onClick={() => setFile(null)}>
              Clear file
            </button>
          )}
          <button onClick={doImport} disabled={importing || (!file && !text.trim())}>
            {importing ? "Reading questions… (this can take a minute)" : "Import"}
          </button>
        </div>
        {error && <p className="error">{error}</p>}
      </section>

      <section className="questions">
        <h2>Questions</h2>
        <label className="library-opts muted">
          <input type="checkbox" checked={aiAssist} onChange={(e) => setAiAssist(e.target.checked)} />
          AI-assisted coding (a separate AI that can edit your code; you can also turn it on mid-interview)
        </label>
        {questions.length === 0 && <p className="muted">No questions yet. Import some to get started.</p>}
        {Object.entries(byCompany).map(([co, qs]) => (
          <div key={co} className="company">
            <h3>{co}</h3>
            {qs.map((q) => (
              <div key={q.id} className="card question">
                <div>
                  <div className="qtitle">
                    {q.title} <span className="pill">{q.part_count} parts</span>
                  </div>
                  <div className="muted">{q.summary}</div>
                </div>
                <div className="actions">
                  <button className="ghost danger" onClick={() => remove(q)}>
                    Delete
                  </button>
                  <button onClick={() => start(q.id)}>Start interview</button>
                </div>
              </div>
            ))}
          </div>
        ))}
      </section>

      {sessions.length > 0 && (
        <section className="history">
          <h2>Past interviews</h2>
          {sessions.map((s) => (
            <div key={s.id} className="card session">
              <span>
                {s.title} <span className="muted">· {s.company}</span>
              </span>
              <span className="muted">{new Date(s.started_at * 1000).toLocaleString()}</span>
              <span>{s.score ? `${s.score}/4` : s.stage === "done" ? "ended" : `part ${s.part_index + 1}`}</span>
              <Link to={s.score !== null ? `/interview/${s.id}/feedback` : `/interview/${s.id}`}>
                {s.score !== null ? "Feedback" : s.stage === "done" ? "Review" : "Resume"}
              </Link>
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
