# Drive Data Agent

An LLM agent that answers plain-English questions about the files already
sitting in a Google Drive — spreadsheets, invoices, contracts, decks — and
returns a written answer or a chart, without the user writing a formula or
opening a pivot table.

## Why

A small business owner or analyst has real data scattered across a Drive
folder — a sales spreadsheet, some invoices, a signed contract, a QBR deck —
but no data analyst on staff and no time to build pivot tables. This agent
connects once to their Drive, and from then on they just ask:

- *"What were my top 3 expense categories last month?"*
- *"Plot revenue by product line."*
- *"What are the payment terms in the vendor contract?"*
- *"Compare Q1 revenue in the spreadsheet against what the contract says about pricing."*

and it works out which file(s) answer the question and how — including
hybrid questions that need both a spreadsheet and a document, since it's a
tool-using agent rather than a fixed pipeline.

## Architecture

One LLM agent, driven by tool-use, with four tools:

| Tool | Responsibility |
|---|---|
| `list_drive_files` | Lists files in the connected Drive |
| `load_file` | Downloads and parses a file — spreadsheets become a pandas dataframe, documents get chunked and embedded |
| `run_python` | Runs pandas/matplotlib code against loaded dataframes, in a sandboxed subprocess |
| `search_docs` | Semantic search over indexed documents, returns cited snippets |

There's no hand-written classifier deciding "is this a spreadsheet question
or a document question" — the model picks the tool(s) each question needs,
the same way Claude's/ChatGPT's own code-interpreter works. That's also why
hybrid questions just work: the agent calls more than one tool in the same
turn when it needs to.

**Model provider** is swappable at runtime — Claude, GPT (OpenAI), and
Gemini are one click each from a sidebar dropdown, plus any other
[litellm](https://docs.litellm.ai/docs/providers)-supported provider
(NVIDIA NIM, local Ollama, ...) via a custom model id. Defaults to
`LLM_MODEL` in `.env`.

**Supported file types:**

| Category | Formats |
|---|---|
| Spreadsheets | `.csv`, `.xlsx`, Google Sheets (exported) |
| Documents | `.pdf`, `.docx`, Google Docs (exported), `.txt` |
| Decks | `.pptx`, Google Slides (exported) |
| Images | receipts / scanned forms, via OCR |
| Data | `.json` |

## Security

The sandbox that executes LLM-generated code was adversarially tested
against itself, not just reviewed by inspection:

- **Sandbox escape (critical):** the classic Python technique
  (`().__class__.__bases__[0].__subclasses__()` → `subprocess.Popen`)
  bypassed the original builtins whitelist entirely — proven by actually
  running a shell command through it. Fixed with an AST check that rejects
  dunder attribute access and import statements before code ever executes.
- **Arbitrary local file read (high):** pandas' own `read_*` functions
  (`read_csv`, `read_pickle`, ...) needed neither dunder access nor an
  import to reach — proven by actually reading `/etc/passwd` through it.
  Fixed by blocking that specific attribute family; the sandbox never
  legitimately needs it since files are loaded before code runs.
- **Indirect prompt injection:** text from loaded documents flows back into
  the model's context via `search_docs`. A malicious document could try to
  manipulate the agent's answer — the fixes above cap the worst-case blast
  radius (no shell exec, no arbitrary file reads) even if that succeeds.

Both proof-of-concept exploits and their fixes were re-verified against the
real sandbox before and after, alongside a regression check that normal
pandas/matplotlib usage still works. Full detail in
[Known limitations](#known-limitations).

## Tech stack

Python · [litellm](https://docs.litellm.ai/) (multi-provider LLM tool-use) ·
pandas / matplotlib · [ChromaDB](https://www.trychroma.com/) (local vector
store, no embedding API needed) · Streamlit · Google Drive API ·
pdfplumber / python-docx / python-pptx / pytesseract

## Getting started

1. **Google Cloud OAuth client** (one-time, manual — this step has to
   happen in Google's console, it can't be scripted):
   - [console.cloud.google.com](https://console.cloud.google.com) → create/select a project
   - Enable the **Google Drive API**
   - APIs & Services → Credentials → **Create OAuth client ID** → Application type **Desktop app**
   - Download the JSON, save it as `credentials.json` in this directory
   - Add your own Google account under **OAuth consent screen → Test users**
     (this app requests read-only Drive access and isn't submitted for
     Google's public verification review, so only test users can log in —
     the right scope for a personal deployment)

2. **Install:**
   ```bash
   python3 -m venv .venv && source .venv/bin/activate   # or activate.fish for fish shell
   pip install -r requirements.txt
   cp .env.example .env   # then set LLM_MODEL + its matching API key
   ```
   OCR (`pytesseract`) also needs the `tesseract-ocr` system package
   (`apt install tesseract-ocr` / `brew install tesseract`).

3. **Run:**
   ```bash
   streamlit run src/app.py
   ```
   First run opens a browser tab for the Drive consent screen; the token
   is cached in `data/token.json` (permissioned `600`) afterward.

## Known limitations

Upgrade paths, not bugs:

- **Sandbox isolation** is process isolation + a builtins whitelist + the
  AST guard described above — real, and verified against real exploit
  attempts, but still not a container. Don't expose this to untrusted
  users without one.
- **Multi-sheet Excel workbooks** stack into one dataframe with a `_sheet`
  column rather than being modeled as separate queryable tables.
- **Google Sheets export** only pulls the active sheet (a Drive API export
  limitation, not this app's).
- **`list_drive_files`** fetches up to 1000 items (Drive API's per-request
  max) with no further pagination — fine for a personal Drive, an upgrade
  path if you have more.
