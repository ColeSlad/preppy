export type Stage = "clarify" | "design" | "implement" | "test" | "done";

export interface QuestionSummary {
  id: number;
  title: string;
  company: string;
  summary: string;
  source_name: string | null;
  created_at: number;
  part_count: number;
}

export interface VisiblePart {
  index: number;
  prompt: string;
  constraints: string;
  examples: string;
  starter_code: string;
  test_count: number;
}

export interface TestResult {
  test: string;
  passed: boolean;
  error: string | null;
}

export interface RunResult {
  mode: "run" | "test";
  stdout: string;
  stderr: string;
  exit_code: number | null;
  timed_out: boolean;
  tests: TestResult[] | null;
}

export interface Feedback {
  overall_score: number;
  verdict: string;
  summary: string;
  parts_completed: number;
  categories: { name: string; score: number; evidence: string }[];
  strengths: string[];
  improvements: string[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  display: string;
}

export interface SessionState {
  id: number;
  question: { id: number; title: string; company: string; part_count: number };
  stage: Stage;
  part_index: number;
  parts: VisiblePart[];
  code: string;
  scratchpad: string;
  last_run: RunResult | null;
  feedback: Feedback | null;
  started_at: number;
  ended_at: number | null;
  paused_at: number | null;
  paused_secs: number;
  ai_assist: boolean;
  transcript: ChatMessage[];
  assist_transcript: ChatMessage[];
}

export interface SessionSummary {
  id: number;
  question_id: number;
  title: string;
  company: string;
  stage: Stage;
  part_index: number;
  started_at: number;
  ended_at: number | null;
  score: number | null;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new Error(detail);
  }
  return res.json();
}

const post = (url: string, body: unknown) =>
  fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  questions: () => fetch("/api/questions").then(json<QuestionSummary[]>),
  deleteQuestion: (id: number) => fetch(`/api/questions/${id}`, { method: "DELETE" }).then(json),
  importQuestions: (form: FormData) =>
    fetch("/api/questions/import", { method: "POST", body: form }).then(json<{ ids: number[] }>),
  sessions: () => fetch("/api/sessions").then(json<SessionSummary[]>),
  createSession: (question_id: number, ai_assist: boolean) =>
    post("/api/sessions", { question_id, ai_assist }).then(json<SessionState>),
  toggleAssist: (id: number, enabled: boolean) =>
    post(`/api/sessions/${id}/assist/toggle`, { enabled }).then(json<SessionState>),
  session: (id: number) => fetch(`/api/sessions/${id}`).then(json<SessionState>),
  saveWorkspace: (id: number, code: string, scratchpad: string) =>
    fetch(`/api/sessions/${id}/workspace`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, scratchpad }),
    }),
  run: (id: number, code: string, mode: "run" | "test") =>
    post(`/api/sessions/${id}/run`, { code, mode }).then(json<RunResult>),
  pause: (id: number, paused: boolean) => post(`/api/sessions/${id}/pause`, { paused }).then(json<SessionState>),
  feedback: (id: number) => post(`/api/sessions/${id}/feedback`, {}).then(json<Feedback>),
};

export type StreamEvent =
  | { type: "text"; text: string }
  | { type: "message_end"; display?: string }
  | { type: "code"; code: string }
  | { type: "discard" }
  | { type: "state"; state: SessionState }
  | { type: "done"; state?: SessionState }
  | { type: "error"; message: string };

/** Send a chat turn to the interviewer and call onEvent for each server-sent event. */
export function sendMessage(
  id: number,
  body: { text: string | null; code: string; scratchpad: string },
  onEvent: (e: StreamEvent) => void,
) {
  return stream(`/api/sessions/${id}/message`, body, onEvent);
}

/** Send a request to the AI coding assistant; it streams text and `code` events. */
export function sendAssist(id: number, body: { text: string; code: string }, onEvent: (e: StreamEvent) => void) {
  return stream(`/api/sessions/${id}/assist`, body, onEvent);
}

async function stream(url: string, body: unknown, onEvent: (e: StreamEvent) => void) {
  const res = await post(url, body);
  if (!res.ok || !res.body) throw new Error(`Request failed: ${res.status}`);
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += value;
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i);
      buf = buf.slice(i + 2);
      if (chunk.startsWith("data: ")) onEvent(JSON.parse(chunk.slice(6)));
    }
  }
}
