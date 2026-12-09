import Editor, { OnMount } from "@monaco-editor/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Group, Panel, Separator, useDefaultLayout } from "react-resizable-panels";
import { useNavigate, useParams } from "react-router-dom";
import { api, ChatMessage, RunResult, sendAssist, sendMessage, SessionState } from "../api";
import Chat from "../components/Chat";
import Console from "../components/Console";
import ProblemPanel from "../components/ProblemPanel";
import StageBar from "../components/StageBar";

export default function Interview() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [state, setState] = useState<SessionState | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [scratchpad, setScratchpad] = useState("");
  const [tab, setTab] = useState<"code" | "design">("code");
  const roomLayout = useDefaultLayout({ id: "preppy-room" });
  const leftLayout = useDefaultLayout({ id: "preppy-left" });
  const rightLayout = useDefaultLayout({ id: "preppy-right" });
  const bottomLayout = useDefaultLayout({ id: "preppy-bottom" });
  const [assistMessages, setAssistMessages] = useState<ChatMessage[]>([]);
  const [assistStreaming, setAssistStreaming] = useState<string | null>(null);
  const [assistBusy, setAssistBusy] = useState(false);
  const [run, setRun] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);

  // Refs so editor keybindings and the stream handler always see current values.
  const codeRef = useRef(code);
  const scratchRef = useRef(scratchpad);
  codeRef.current = code;
  scratchRef.current = scratchpad;
  const started = useRef(false);
  const stateRef = useRef<SessionState | null>(null);

  const applyState = useCallback((s: SessionState) => {
    const prev = stateRef.current;
    stateRef.current = s;
    setState(s);
    // A new part was revealed: add its starter code below what's in the editor.
    if (prev && s.part_index > prev.part_index) {
      const starter = s.parts[s.part_index]?.starter_code?.trim();
      if (starter && !codeRef.current.includes(starter)) {
        setCode((c) => `${c.trimEnd()}\n\n\n# --- Part ${s.part_index + 1} ---\n${starter}\n`);
      }
      setTab("code");
    }
  }, []);

  const talk = useCallback(
    async (text: string | null) => {
      setBusy(true);
      setError(null);
      if (text) setMessages((m) => [...m, { role: "user", display: text }]);
      setStreamingText("");
      let current = "";
      try {
        await sendMessage(id, { text, code: codeRef.current, scratchpad: scratchRef.current }, (e) => {
          if (e.type === "text") {
            current += e.text;
            setStreamingText(current);
          } else if (e.type === "message_end") {
            const done = current;
            if (done) setMessages((m) => [...m, { role: "assistant", display: done }]);
            current = "";
            setStreamingText("");
          } else if (e.type === "discard") {
            current = "";
            setStreamingText("");
          } else if ((e.type === "state" || e.type === "done") && e.state) {
            applyState(e.state);
          } else if (e.type === "error") {
            setError(e.message);
          }
        });
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setStreamingText(null);
        setBusy(false);
      }
    },
    [id, applyState],
  );

  // Ask the AI coding assistant; it edits solution.py, so the editor is read-only until it finishes.
  const askAssistant = useCallback(
    async (text: string) => {
      setAssistBusy(true);
      setError(null);
      setAssistMessages((m) => [...m, { role: "user", display: text }]);
      setAssistStreaming("");
      setTab("code");
      let current = "";
      try {
        await sendAssist(id, { text, code: codeRef.current }, (e) => {
          if (e.type === "text") {
            current += e.text;
            setAssistStreaming(current);
          } else if (e.type === "message_end") {
            const done = e.display ?? current;
            if (done) setAssistMessages((m) => [...m, { role: "assistant", display: done }]);
            current = "";
            setAssistStreaming("");
          } else if (e.type === "discard") {
            current = "";
            setAssistStreaming("");
          } else if (e.type === "code") {
            setCode(e.code);
          } else if (e.type === "error") {
            setError(e.message);
          }
        });
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setAssistStreaming(null);
        setAssistBusy(false);
      }
    },
    [id],
  );

  useEffect(() => {
    api
      .session(id)
      .then((s) => {
        stateRef.current = s;
        setState(s);
        setMessages(s.transcript);
        setAssistMessages(s.assist_transcript);
        setCode(s.code);
        setScratchpad(s.scratchpad);
        setRun(s.last_run);
        // Open the call with the interviewer's introduction.
        if (s.transcript.length === 0 && s.stage !== "done" && !started.current) {
          started.current = true;
          talk(null);
        }
      })
      .catch((e) => setError(e.message));
  }, [id, talk]);

  // Autosave the editor and scratchpad.
  useEffect(() => {
    if (!state) return;
    const t = setTimeout(() => api.saveWorkspace(id, code, scratchpad), 800);
    return () => clearTimeout(t);
  }, [id, code, scratchpad, state]);

  const doRun = useCallback(
    async (mode: "run" | "test") => {
      setRunning(true);
      try {
        setRun(await api.run(id, codeRef.current, mode));
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setRunning(false);
      }
    },
    [id],
  );
  const runRef = useRef(doRun);
  runRef.current = doRun;

  const onMount: OnMount = (editor, monaco) => {
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => runRef.current("run"));
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Quote, () => runRef.current("test"));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey)) return;
      if (e.key === "Enter" && (e.target as HTMLElement).tagName !== "TEXTAREA") {
        e.preventDefault();
        runRef.current("run");
      } else if (e.key === "'") {
        e.preventDefault();
        runRef.current("test");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggleAssist = () => {
    const s = stateRef.current;
    if (!s) return;
    api.toggleAssist(id, !s.ai_assist).then(applyState, (e) => setError(String(e)));
  };

  const togglePause = () => {
    const s = stateRef.current;
    if (!s) return;
    api.pause(id, s.paused_at === null).then(applyState, (e) => setError(String(e)));
  };

  if (!state) return <main className="loading">{error ?? "Loading…"}</main>;
  const over = state.stage === "done";

  return (
    <main className="interview">
      <StageBar
        title={state.question.title}
        company={state.question.company}
        stage={state.stage}
        part={state.part_index}
        partCount={state.question.part_count}
        startedAt={state.started_at}
        endedAt={state.ended_at}
        pausedAt={state.paused_at}
        pausedSecs={state.paused_secs}
        onTogglePause={togglePause}
      />
      <Group className="room" {...roomLayout}>
        <Panel id="left" defaultSize="40%" minSize={320}>
          <Group orientation="vertical" {...leftLayout}>
            <Panel id="problem" defaultSize="40%" minSize={60}>
              <ProblemPanel parts={state.parts} partCount={state.question.part_count} />
            </Panel>
            <Separator className="sep" />
            <Panel id="chat" minSize={160} className="pane">
              <Chat messages={messages} streamingText={streamingText} busy={busy} disabled={over} onSend={talk} />
              {error && <div className="error banner">{error}</div>}
            </Panel>
          </Group>
        </Panel>
        <Separator className="sep" />
        <Panel id="right" minSize={360}>
          <Group orientation="vertical" {...rightLayout}>
            <Panel id="editor" minSize={120} className="pane">
          <div className="toolbar">
            <div className="tabs">
              <button className={tab === "code" ? "tab active" : "tab"} onClick={() => setTab("code")}>
                solution.py
              </button>
              <button className={tab === "design" ? "tab active" : "tab"} onClick={() => setTab("design")}>
                Design notes
              </button>
            </div>
            <div className="row">
              {!over && (
                <button
                  className={state.ai_assist ? "ghost assist-toggle on" : "ghost assist-toggle"}
                  disabled={assistBusy}
                  onClick={toggleAssist}
                  title="A separate AI that can edit your code. Your interviewer sees how you use it."
                >
                  AI assist: {state.ai_assist ? "on" : "off"}
                </button>
              )}
              <button className="ghost" disabled={running} onClick={() => doRun("run")}>
                Run ⌘↵
              </button>
              <button className="ghost" disabled={running} onClick={() => doRun("test")}>
                Run tests ⌘'
              </button>
              {over ? (
                <button onClick={() => navigate(`/interview/${id}/feedback`)}>Get feedback</button>
              ) : (
                <button
                  className="ghost danger"
                  disabled={busy}
                  onClick={() => talk("I'd like to end the interview here, thanks.")}
                >
                  End interview
                </button>
              )}
            </div>
          </div>
          <div className="editor">
            {tab === "code" ? (
              <Editor
                language="python"
                theme="vs-dark"
                value={code}
                onChange={(v) => setCode(v ?? "")}
                onMount={onMount}
                options={{
                  fontSize: 14,
                  minimap: { enabled: false },
                  scrollBeyondLastLine: false,
                  tabSize: 4,
                  readOnly: assistBusy,
                  readOnlyMessage: { value: "The AI assistant is editing…" },
                }}
              />
            ) : (
              <textarea
                className="scratchpad"
                value={scratchpad}
                onChange={(e) => setScratchpad(e.target.value)}
                placeholder={
                  "Sketch your approach: assumptions, data structures, algorithm, complexity.\nYour interviewer can see this."
                }
              />
            )}
          </div>
            </Panel>
            <Separator className="sep" />
            <Panel id="bottom" defaultSize="30%" minSize={40}>
              {state.ai_assist ? (
                <Group {...bottomLayout}>
                  <Panel id="console" minSize={160}>
                    <Console result={run} running={running} />
                  </Panel>
                  <Separator className="sep" />
                  <Panel id="assistant" defaultSize="55%" minSize={220} className="pane">
                    <Chat
                      title="AI assistant"
                      messages={assistMessages}
                      streamingText={assistStreaming}
                      busy={assistBusy}
                      disabled={over}
                      quick={false}
                      placeholder="Ask the AI to write or change your code… (Enter to send)"
                      onSend={askAssistant}
                    />
                  </Panel>
                </Group>
              ) : (
                <Console result={run} running={running} />
              )}
            </Panel>
          </Group>
        </Panel>
      </Group>
    </main>
  );
}
