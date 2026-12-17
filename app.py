# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "flask",
#     "ollama",
# ]
# ///

import json
import re
import time
from queue import Empty, Queue
from threading import Thread

from flask import Flask, Response, render_template_string, request, stream_with_context
from ollama import chat

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 MB limit

MODEL = "qwen2.5-coder:7b"
MAX_STEPS = 6
SMALL_FILE_LINE_THRESHOLD = 150

HTML_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Local Briefing Desk — Espresso &amp; Slate</title>
  <style>
    :root {
      --bg: #141210;
      --bg-grad-a: rgba(209, 128, 76, 0.08);
      --bg-grad-b: rgba(110, 138, 168, 0.08);
      --card: #1d1a17;
      --card-elevated: #231f1b;
      --ink: #ede5dc;
      --ink-soft: #a3978a;
      --border: #322c26;
      --border-soft: #29241f;
      --accent: #c97a4b;
      --accent-hover: #b46638;
      --sage-bg: #1b281e;
      --sage-border: #314b37;
      --sage-ink: #9fd1a8;
      --amber-bg: #2a2115;
      --amber-border: #594322;
      --amber-ink: #e8be7a;
      --err-bg: #2c1817;
      --err-border: #5c2b28;
      --err-ink: #f09c95;
      --code-bg: #171412;
      --shadow: 0 14px 34px rgba(0, 0, 0, 0.38);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      font-family: "Georgia", "Cambria", "Times New Roman", serif;
      color: var(--ink);
      background:
        radial-gradient(circle at 14% 12%, var(--bg-grad-a), transparent 38%),
        radial-gradient(circle at 86% 88%, var(--bg-grad-b), transparent 42%),
        linear-gradient(180deg, #12100e 0%, var(--bg) 100%);
      padding: 2.5rem 1.25rem 4rem;
      line-height: 1.65;
    }

    .container {
      max-width: 840px;
      margin: 0 auto;
    }

    header {
      text-align: center;
      margin-bottom: 2rem;
    }

    .badge {
      display: inline-block;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.72rem;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      color: var(--sage-ink);
      background: var(--sage-bg);
      border: 1px solid var(--sage-border);
      padding: 0.28rem 0.78rem;
      border-radius: 999px;
      margin-bottom: 0.85rem;
    }

    h1 {
      margin: 0 0 0.45rem;
      font-size: 2rem;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: #f6efe7;
    }

    .subtitle {
      margin: 0 auto;
      max-width: 560px;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.95rem;
      color: var(--ink-soft);
    }

    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 1.4rem 1.6rem;
      margin-top: 1.25rem;
      box-shadow: var(--shadow);
    }

    .upload-card {
      display: flex;
      flex-direction: column;
      gap: 1rem;
    }

    .dropzone {
      position: relative;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      gap: 0.4rem;
      padding: 1.8rem 1.25rem;
      border: 2px dashed #423930;
      border-radius: 12px;
      background: var(--card-elevated);
      cursor: pointer;
      transition: border-color 0.2s ease, background 0.2s ease;
      font-family: system-ui, -apple-system, sans-serif;
    }

    .dropzone:hover {
      border-color: var(--accent);
      background: #28231e;
    }

    .dropzone-icon {
      font-size: 1.55rem;
      line-height: 1;
      margin-bottom: 0.15rem;
    }

    .dropzone-title {
      font-weight: 600;
      color: var(--ink);
      font-size: 0.95rem;
    }

    .dropzone-hint {
      font-size: 0.8rem;
      color: var(--ink-soft);
    }

    #file-name {
      font-size: 0.83rem;
      color: #e49b6d;
      font-weight: 600;
      margin-top: 0.2rem;
    }

    input[type="file"] {
      position: absolute;
      inset: 0;
      opacity: 0;
      cursor: pointer;
    }

    .actions {
      display: flex;
      justify-content: flex-end;
      align-items: center;
      gap: 0.75rem;
    }

    button {
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.92rem;
      font-weight: 600;
      color: #fffaf5;
      background: var(--accent);
      border: none;
      border-radius: 10px;
      padding: 0.65rem 1.35rem;
      cursor: pointer;
      box-shadow: 0 6px 16px rgba(0, 0, 0, 0.35);
      transition: background 0.18s ease, transform 0.12s ease;
    }

    button:hover:not(:disabled) {
      background: var(--accent-hover);
      transform: translateY(-1px);
    }

    button:disabled {
      opacity: 0.55;
      cursor: wait;
    }

    .status {
      display: flex;
      align-items: center;
      gap: 0.7rem;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.9rem;
      font-weight: 500;
      background: var(--amber-bg);
      border-color: var(--amber-border);
      color: var(--amber-ink);
      padding: 0.95rem 1.25rem;
    }

    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: #dfa347;
      flex-shrink: 0;
      animation: pulse 1.3s ease-in-out infinite;
    }

    .status.done {
      background: var(--sage-bg);
      border-color: var(--sage-border);
      color: var(--sage-ink);
    }

    .status.done .dot {
      background: #6ec280;
      animation: none;
    }

    .status.error {
      background: var(--err-bg);
      border-color: var(--err-border);
      color: var(--err-ink);
    }

    .status.error .dot {
      background: #e26d64;
      animation: none;
    }

    @keyframes pulse {
      0%, 100% { transform: scale(1); opacity: 1; }
      50% { transform: scale(1.35); opacity: 0.45; }
    }

    .card-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid var(--border);
      padding-bottom: 0.7rem;
      margin-bottom: 1rem;
    }

    h2, h3 {
      margin: 0;
      font-size: 1.15rem;
      color: #f4ece3;
    }

    .card-label {
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.72rem;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: var(--ink-soft);
    }

    .md-body {
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.95rem;
      line-height: 1.65;
      color: var(--ink);
      background: var(--code-bg);
      border: 1px solid var(--border-soft);
      border-radius: 12px;
      padding: 1.1rem 1.3rem;
    }

    .md-body h1, .md-body h2, .md-body h3, .md-body h4 {
      margin: 1rem 0 0.45rem;
      color: #f3dfd0;
      font-family: "Georgia", serif;
    }

    .md-body h1:first-child, .md-body h2:first-child, .md-body h3:first-child {
      margin-top: 0;
    }

    .md-body p {
      margin: 0.45rem 0;
    }

    .md-body ul, .md-body ol {
      margin: 0.45rem 0 0.7rem;
      padding-left: 1.4rem;
    }

    .md-body li {
      margin: 0.25rem 0;
    }

    .md-body code {
      font-family: "JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, monospace;
      font-size: 0.85em;
      background: #25201c;
      border: 1px solid #383029;
      padding: 0.12rem 0.38rem;
      border-radius: 5px;
      color: #f0b892;
    }

    .md-body pre {
      margin: 0.65rem 0;
      background: #12100e;
      border: 1px solid #2d2722;
      border-radius: 10px;
      padding: 0.85rem 1rem;
      overflow-x: auto;
    }

    .md-body pre code {
      background: none;
      border: none;
      padding: 0;
      color: #e6ddd3;
      font-size: 0.84rem;
    }

    pre.trace-box {
      margin: 0;
      background: var(--code-bg);
      border: 1px solid var(--border-soft);
      border-radius: 12px;
      padding: 1rem 1.1rem;
      overflow-x: auto;
      white-space: pre-wrap;
      font-family: "JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, monospace;
      font-size: 0.84rem;
      line-height: 1.6;
      color: #c7bdb2;
    }

    footer {
      text-align: center;
      margin-top: 2rem;
      font-family: system-ui, -apple-system, sans-serif;
      font-size: 0.78rem;
      color: var(--ink-soft);
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="badge">Local &bull; Ollama &bull; Private</div>
      <h1>Local Briefing Desk</h1>
      <p class="subtitle">
        Drop in a note, log, CSV, or source file and watch the agent inspect it step by step on your machine.
      </p>
    </header>

    <form id="upload-form" class="card upload-card" method="post" enctype="multipart/form-data">
      <label class="dropzone" for="file-input">
        <input type="file" name="file" id="file-input" accept=".txt,.md,.csv,.log,.py,.js,.ts,.json,.yaml,.yml,.sql" required />
        <div class="dropzone-icon">&#128214;</div>
        <div class="dropzone-title">Click to choose a file</div>
        <div class="dropzone-hint">.txt, .md, .csv, .log, .py, .js, .ts, .json, .yaml, .sql (up to 5 MB)</div>
        <div id="file-name"></div>
      </label>
      <div class="actions">
        <button type="submit" id="submit-btn">Generate Briefing</button>
      </div>
    </form>

    <div id="status-box" class="card status" style="display:none;">
      <span class="dot"></span>
      <span id="status-text">Idle</span>
    </div>

    <div id="briefing-card" class="card" style="display:none;">
      <div class="card-header">
        <h2 id="briefing-title">Briefing</h2>
        <span class="card-label">Summary</span>
      </div>
      <div id="briefing-content" class="md-body"></div>
    </div>

    <div id="trace-card" class="card" style="display:none;">
      <div class="card-header">
        <h3>Live Agent Trace</h3>
        <span class="card-label">Tool Calls &amp; Timing</span>
      </div>
      <pre id="trace-content" class="trace-box"></pre>
    </div>

    <footer>Running strictly on 127.0.0.1 &mdash; no files leave your computer.</footer>
  </div>

  <script>
    const form = document.getElementById("upload-form");
    const fileInput = document.getElementById("file-input");
    const fileNameLabel = document.getElementById("file-name");
    const submitBtn = document.getElementById("submit-btn");
    const statusBox = document.getElementById("status-box");
    const statusText = document.getElementById("status-text");
    const briefingCard = document.getElementById("briefing-card");
    const briefingTitle = document.getElementById("briefing-title");
    const briefingContent = document.getElementById("briefing-content");
    const traceCard = document.getElementById("trace-card");
    const traceContent = document.getElementById("trace-content");

    function escapeHtml(str) {
      return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function formatInline(text) {
      let out = escapeHtml(text);
      out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
      out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      out = out.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
      return out;
    }

    function renderMarkdown(md) {
      const lines = md.replace(/\r\n/g, "\n").split("\n");
      let html = "";
      let inCode = false;
      let codeBuf = [];
      let listType = null;

      function closeList() {
        if (listType) {
          html += listType === "ul" ? "</ul>" : "</ol>";
          listType = null;
        }
      }

      for (const rawLine of lines) {
        if (rawLine.trim().startsWith("```")) {
          closeList();
          if (!inCode) {
            inCode = true;
            codeBuf = [];
          } else {
            html += "<pre><code>" + escapeHtml(codeBuf.join("\n")) + "</code></pre>";
            inCode = false;
          }
          continue;
        }

        if (inCode) {
          codeBuf.push(rawLine);
          continue;
        }

        const trimmed = rawLine.trim();
        if (!trimmed) {
          closeList();
          continue;
        }

        const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
        if (headingMatch) {
          closeList();
          const level = headingMatch[1].length;
          html += `<h${level}>${formatInline(headingMatch[2])}</h${level}>`;
          continue;
        }

        const ulMatch = trimmed.match(/^[-*+]\s+(.*)$/);
        if (ulMatch) {
          if (listType !== "ul") {
            closeList();
            html += "<ul>";
            listType = "ul";
          }
          html += `<li>${formatInline(ulMatch[1])}</li>`;
          continue;
        }

        const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
        if (olMatch) {
          if (listType !== "ol") {
            closeList();
            html += "<ol>";
            listType = "ol";
          }
          html += `<li>${formatInline(olMatch[1])}</li>`;
          continue;
        }

        closeList();
        html += `<p>${formatInline(trimmed)}</p>`;
      }

      if (inCode) {
        html += "<pre><code>" + escapeHtml(codeBuf.join("\n")) + "</code></pre>";
      }
      closeList();
      return html;
    }

    fileInput.addEventListener("change", () => {
      if (fileInput.files.length) {
        fileNameLabel.textContent = "Selected: " + fileInput.files[0].name;
      } else {
        fileNameLabel.textContent = "";
      }
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!fileInput.files.length) return;

      const formData = new FormData();
      formData.append("file", fileInput.files[0]);

      submitBtn.disabled = true;
      statusBox.className = "card status";
      statusBox.style.display = "flex";
      statusText.textContent = "Uploading file and starting local agent...";
      briefingCard.style.display = "none";
      traceCard.style.display = "block";
      traceContent.textContent = "";

      try {
        const resp = await fetch("/stream", { method: "POST", body: formData });
        if (!resp.ok) {
          const errText = await resp.text();
          statusBox.className = "card status error";
          statusText.textContent = "Error: " + errText;
          submitBtn.disabled = false;
          return;
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const parts = buffer.split("\n\n");
          buffer = parts.pop() ?? "";

          for (const part of parts) {
            for (const line of part.split("\n")) {
              if (!line.startsWith("data: ")) continue;
              const payload = JSON.parse(line.slice(6));

              if (payload.type === "status") {
                statusText.textContent = payload.message;
              } else if (payload.type === "trace") {
                traceContent.textContent += payload.message + "\n";
              } else if (payload.type === "done") {
                statusBox.className = "card status done";
                statusText.textContent = "Completed in " + payload.total_seconds + "s.";
                briefingTitle.textContent = "Briefing — " + payload.filename;
                briefingContent.innerHTML = renderMarkdown(payload.briefing);
                briefingCard.style.display = "block";
              } else if (payload.type === "error") {
                statusBox.className = "card status error";
                statusText.textContent = "Error: " + payload.message;
              }
            }
          }
        }
      } catch (err) {
        statusBox.className = "card status error";
        statusText.textContent = "Request failed: " + err;
      } finally {
        submitBtn.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


def parse_json_tool_call(content: str) -> dict | None:
    cleaned = content.strip()
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    candidate = match.group(1) if match else cleaned

    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return None

    if isinstance(data, dict) and isinstance(data.get("name"), str):
        args = data.get("arguments")
        if not isinstance(args, dict):
            args = {}
        return {"name": data["name"], "arguments": args}
    return None


def run_briefing_agent(filename: str, content: str, event_q: Queue) -> None:
    start_all = time.perf_counter()

    def emit_status(msg: str) -> None:
        print(msg, flush=True)
        event_q.put({"type": "status", "message": msg})

    def emit_trace(msg: str) -> None:
        print(msg, flush=True)
        event_q.put({"type": "trace", "message": msg})

    lines = content.splitlines()
    total_lines = len(lines)
    total_chars = len(content)

    # Fast path for small files: avoid extra tool round-trips when the whole file easily fits.
    if total_lines <= SMALL_FILE_LINE_THRESHOLD and total_chars <= 8000:
        emit_status(f"Small file ({total_lines} lines) — generating direct briefing via '{MODEL}'...")
        emit_trace(f"Fast path: bypassing tool loop for {total_lines}-line file.")
        t0 = time.perf_counter()
        response = chat(
            model=MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a concise technical analyst. Write a brief, direct response with:\n"
                        "1. Overview\n"
                        "2. Implications & Key Takeaways\n"
                        "3. Risks or Open Questions"
                    ),
                },
                {
                    "role": "user",
                    "content": f"File: {filename}\n\n```\n{content}\n```",
                },
            ],
            options={"num_ctx": 4096, "temperature": 0.2},
        )
        elapsed = time.perf_counter() - t0
        emit_trace(f"Direct generation finished in {elapsed:.2f}s.")
        briefing = (response.message.content or "").strip() or "(Empty response from model)"
        event_q.put({
            "type": "done",
            "filename": filename,
            "briefing": briefing,
            "total_seconds": f"{time.perf_counter() - start_all:.2f}",
        })
        return

    def get_file_stats() -> str:
        """Return the filename, total line count, and total character count."""
        return f"filename={filename}, total_lines={total_lines}, total_chars={total_chars}"

    def read_lines(start_line: int, end_line: int) -> str:
        """Read lines from start_line to end_line (1-indexed, inclusive)."""
        start_idx = max(1, start_line) - 1
        end_idx = min(total_lines, end_line)
        if start_idx >= end_idx:
            return "(No lines in range)"
        return "\n".join(f"{i + 1}: {lines[i]}" for i in range(start_idx, end_idx))

    available_tools = {
        "get_file_stats": get_file_stats,
        "read_lines": read_lines,
    }

    def execute_tool(fn_name: str, fn_args: dict, step: int) -> str:
        emit_status(f"Step {step}: running tool '{fn_name}'...")
        emit_trace(f"Step {step} -> call {fn_name}({fn_args})")
        tool_fn = available_tools.get(fn_name)
        if tool_fn is None:
            result = f"Error: unknown tool '{fn_name}'"
        else:
            try:
                result = tool_fn(**fn_args)
            except TypeError as exc:
                result = f"Error calling {fn_name}: {exc}"
        preview = result if len(result) < 240 else result[:240] + "..."
        emit_trace(f"Step {step} <- result: {preview!r}")
        return result

    messages = [
        {
            "role": "system",
            "content": (
                "You are a concise technical analyst agent. Use your tools to inspect the "
                "uploaded file before answering. When ready, write a clear briefing with:\n"
                "1. Overview (what the file is and its structure)\n"
                "2. Implications & Key Takeaways\n"
                "3. Risks, Edge Cases, or Follow-ups"
            ),
        },
        {
            "role": "user",
            "content": f"Inspect '{filename}' and produce a concise briefing on what it implies.",
        },
    ]

    emit_trace(f"Starting agent for '{filename}' ({total_lines} lines, {total_chars} chars) using '{MODEL}'.")

    for step in range(1, MAX_STEPS + 1):
        emit_status(f"Step {step}/{MAX_STEPS}: model thinking via '{MODEL}'...")
        t0 = time.perf_counter()
        response = chat(
            model=MODEL,
            messages=messages,
            tools=[get_file_stats, read_lines],
            options={"num_ctx": 8192, "temperature": 0.2},
        )
        elapsed = time.perf_counter() - t0
        emit_trace(f"Step {step}: Ollama responded in {elapsed:.2f}s")

        messages.append(response.message)
        tool_calls = response.message.tool_calls or []

        if tool_calls:
            for call in tool_calls:
                fn_name = call.function.name
                fn_args = call.function.arguments or {}
                tool_output = execute_tool(fn_name, fn_args, step)
                messages.append({"role": "tool", "tool_name": fn_name, "content": tool_output})
            continue

        fallback = parse_json_tool_call(response.message.content or "")
        if fallback:
            tool_output = execute_tool(fallback["name"], fallback["arguments"], step)
            messages.append({"role": "tool", "tool_name": fallback["name"], "content": tool_output})
            continue

        final_text = (response.message.content or "").strip()
        emit_trace(f"Step {step}: final briefing produced.")
        event_q.put({
            "type": "done",
            "filename": filename,
            "briefing": final_text or "(Empty response from model)",
            "total_seconds": f"{time.perf_counter() - start_all:.2f}",
        })
        return

    msg = f"Stopped after reaching MAX_STEPS ({MAX_STEPS}) without a final briefing."
    emit_trace(msg)
    event_q.put({
        "type": "done",
        "filename": filename,
        "briefing": msg,
        "total_seconds": f"{time.perf_counter() - start_all:.2f}",
    })


@app.get("/")
def index():
    return render_template_string(HTML_PAGE)


@app.post("/stream")
def stream_briefing():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        return "Please select a file first.", 400

    filename = uploaded.filename
    text = uploaded.read().decode("utf-8", errors="replace")
    event_q: Queue = Queue()

    def worker():
        try:
            run_briefing_agent(filename, text, event_q)
        except Exception as exc:
            event_q.put({"type": "error", "message": str(exc)})
        finally:
            event_q.put(None)

    Thread(target=worker, daemon=True).start()

    @stream_with_context
    def generate():
        while True:
            try:
                item = event_q.get(timeout=0.5)
            except Empty:
                yield ": keepalive\n\n"
                continue
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return Response(generate(), mimetype="text/event-stream")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True, threaded=True)