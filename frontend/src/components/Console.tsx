import { RunResult } from "../api";

export default function Console({ result, running }: { result: RunResult | null; running: boolean }) {
  if (running) return <div className="console muted">Running…</div>;
  if (!result)
    return (
      <div className="console muted">
        Run your code with ⌘↵, or run the hidden tests for this part with ⌘'.
      </div>
    );

  const passed = result.tests?.filter((t) => t.passed).length ?? 0;
  return (
    <div className="console">
      {result.tests && (
        <div className={`summary ${passed === result.tests.length ? "ok" : "bad"}`}>
          Tests: {passed}/{result.tests.length} passed
        </div>
      )}
      {result.tests?.map((t, i) => (
        <div key={i} className={`test ${t.passed ? "ok" : "bad"}`}>
          <span>{t.passed ? "✓" : "✗"}</span>
          <code>{t.test}</code>
          {t.error && <div className="err">{t.error}</div>}
        </div>
      ))}
      {result.stdout && <pre>{result.stdout}</pre>}
      {result.stderr && <pre className="stderr">{result.stderr}</pre>}
      {result.timed_out && <div className="bad">Timed out</div>}
      {!result.tests && !result.stdout && !result.stderr && (
        <div className="muted">Finished with exit code {result.exit_code} and no output.</div>
      )}
    </div>
  );
}
