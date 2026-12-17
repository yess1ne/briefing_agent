# Local Briefing Desk

A minimal, local web app that runs a **zero-framework tool-calling agent loop** against local [Ollama](https://ollama.com/) models. Upload a text, code, markdown, CSV, or log file and watch the agent inspect it step by step and stream a concise technical briefing directly in your browser.

Everything runs strictly on `127.0.0.1` — no cloud APIs.

---

## What It Does

- **Custom agent loop (no orchestration frameworks):** Implements the core loop directly in Python (`messages` -> tool dispatch -> `role: "tool"` feedback) with a configurable step cap (`MAX_STEPS = 6`).
- **Built-in file inspection tools:**
  - `get_file_stats()` — returns filename, total line count, and character count.
  - `read_lines(start_line, end_line)` — reads a specific 1-indexed line range from the uploaded file.
- **JSON tool-call fallback parser:** If a local model prints a JSON tool call inside raw `content` instead of native `tool_calls`, the app intercepts and executes it automatically.
- **Small-file fast path:** Files under `150` lines (and `<= 8000` characters) bypass extra tool round-trips for faster local responses.
- **Live progress & trace streaming:** Uses Server-Sent Events (SSE) with `: keepalive` heartbeats to stream step status, tool calls, and timing directly to the UI.
- **Zero-dependency cozy dark UI:** Single-file HTML/CSS/JS frontend (espresso & slate theme) with an offline Markdown renderer—no CDNs or external fonts required.

---

## Prerequisites

1. **Python 3.12+** (automatically fetched by `uv` if not already installed)
2. **[Ollama](https://ollama.com/download)** installed and running locally (`http://localhost:11434`)
3. **[`uv`](https://docs.astral.sh/uv/)** (recommended) — or standard `venv` + `pip`

---

## Quick Start

### 1. Install Ollama & Pull a Model

The default model configured in `app.py` is **`qwen2.5-coder:7b`** (~4.7 GB download).

```bash
ollama pull qwen2.5-coder:7b
```

Make sure the Ollama service is running (on Windows/macOS the desktop app runs it in the background; on Linux you can run `ollama serve`).

### 2. Run the App

#### Option A — Using `uv` (Recommended)

`app.py` includes an inline [PEP 723](https://docs.astral.sh/uv/guides/scripts/) metadata block declaring `flask` and `ollama`, so `uv` handles the isolated environment and dependencies automatically on first run:

```bash
uv run app.py
```

#### Option B — Standard `uv` Project (`pyproject.toml`)

If you're managing the folder as a `uv` project:

```bash
uv add flask ollama
uv run python app.py
```

#### Option C — Classic `venv` + `pip`

```bash
python -m venv .venv
# Windows (Git Bash): source .venv/Scripts/activate
# Windows (CMD):      .venv\Scripts\activate
# macOS / Linux:      source .venv/bin/activate

pip install flask ollama
python app.py
```

### 3. Open in Browser

Visit **http://127.0.0.1:5000**, upload a supported file (`.txt`, `.md`, `.csv`, `.log`, `.py`, `.js`, `.ts`, `.json`, `.yaml`, `.yml`, `.sql`, up to 5 MB), and click **Generate Briefing**.

---

## Changing the Model

To use a different local model, pull it with Ollama and update the `MODEL` constant at the top of `app.py`:

```python
MODEL = "qwen2.5-coder:7b"  # change this to your pulled model tag
```

Examples depending on your hardware and use case:

| Use Case | Model Tag | Approx. Size | Pull Command |
| :--- | :--- | :--- | :--- |
| Default (code & structured text) | `qwen2.5-coder:7b` | ~4.7 GB | `ollama pull qwen2.5-coder:7b` |
| Faster / lower-RAM alternative | `qwen2.5-coder:3b` | ~2.0 GB | `ollama pull qwen2.5-coder:3b` |
| General prose & non-code text | `qwen2.5:7b` | ~4.7 GB | `ollama pull qwen2.5:7b` |
| Lighter/tiny coding model | `qwen2.5-coder:1.5b` | ~1.0 GB | `ollama pull qwen2.5-coder:1.5b` |

> **Tip:** Larger models (or longer context windows) consume more VRAM/RAM. If generation feels slow, try a smaller tag or lower `num_ctx` in `app.py`.

---

## Dependencies

- **Third-party Python packages:**
  - `flask` — local HTTP server, template rendering, and SSE streaming
  - `ollama` — official Python client for local Ollama inference
- **Standard library modules:** `json`, `re`, `time`, `queue`, `threading`
- **Frontend:** Vanilla HTML/CSS/JS embedded inside `app.py` (no npm, no external libraries)

---

## Configuration Knobs (`app.py`)

| Constant | Default | Description |
| :--- | :--- | :--- |
| `MODEL` | `"qwen2.5-coder:7b"` | Ollama model tag used for inference |
| `MAX_STEPS` | `6` | Maximum agent tool-calling iterations before stopping |
| `SMALL_FILE_LINE_THRESHOLD` | `150` | Files at or below this line count (and `<= 8000` chars) skip the tool loop |
| `MAX_CONTENT_LENGTH` | `5 * 1024 * 1024` | Max upload size (5 MB) |