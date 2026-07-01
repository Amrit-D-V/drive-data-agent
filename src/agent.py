from __future__ import annotations

import os
import re

import litellm

from . import drive_client, sandbox, vectorstore
from .parsers import parse

MODEL = os.environ.get("LLM_MODEL", "claude-sonnet-5")

SYSTEM_PROMPT = """You are a data analyst agent. The user has files in their \
Google Drive — spreadsheets, invoices, contracts, reports, decks — and asks \
questions about them in plain English. Your job is to find the right file(s), \
load them, and answer using your tools. Never guess at numbers — compute them \
with run_python against the real loaded data, or quote them from search_docs \
results with their source.

For spreadsheet/table data: write pandas code in run_python. Whenever the \
answer is a breakdown, distribution, comparison, or trend (counts by group, \
values over time, top-N, etc.) — draw it with plt too, not just a text list; \
a chart is the default for that kind of answer, not something the user has \
to ask for separately. Only skip the chart for a single scalar answer (a \
total, an average, a yes/no). Assign a scalar/table answer to a variable \
named `result` if you want to report a concrete number back.

For documents (PDFs, contracts, decks): use search_docs and cite the source \
snippet the answer came from.

Load a file's full contents with load_file before trying to query it — you'll \
have already seen its id/name/mimeType from list_drive_files."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_drive_files",
            "description": "List files in the user's connected Google Drive.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Optional Drive search query, e.g. \"name contains 'sales'\""},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "load_file",
            "description": "Download and parse a Drive file so it can be queried. Tabular files become a pandas dataframe usable in run_python; documents get chunked and indexed for search_docs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_id": {"type": "string"},
                    "name": {"type": "string"},
                    "mime_type": {"type": "string"},
                },
                "required": ["file_id", "name", "mime_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Run pandas/matplotlib code against loaded dataframes (referenced by their variable name from load_file's response). pd, plt, np are pre-imported. Set `result = ...` to return a value; draw a chart with plt to have it captured.",
            "parameters": {
                "type": "object",
                "properties": {"code": {"type": "string"}},
                "required": ["code"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_docs",
            "description": "Semantic search over indexed documents (PDFs, contracts, decks, OCR'd receipts).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer", "default": 5},
                },
                "required": ["query"],
            },
        },
    },
]


def _var_name(file_name: str) -> str:
    stem = re.sub(r"\W+", "_", file_name.rsplit(".", 1)[0]).strip("_").lower()
    return f"df_{stem}" or "df_data"


class DriveDataAgent:
    def __init__(self, model: str | None = None):
        self.model = model or MODEL
        self.messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.dataframes: dict = {}
        self.last_chart: str | None = None

    def _list_drive_files(self, query: str | None = None) -> str:
        files = drive_client.list_files(query=query)
        if not files:
            return "No files found."
        return "\n".join(
            f"{f['id']}\t{f['name']}\t{f['mimeType']}\tsize_bytes={f.get('size', 'n/a (folder or Google-native doc)')}"
            for f in files
        )

    def _load_file(self, file_id: str, name: str, mime_type: str) -> str:
        path = drive_client.download_file(file_id, name, mime_type)
        kind, data = parse(path, name)
        if kind == "table":
            var = _var_name(name)
            self.dataframes[var] = data
            return (f"Loaded '{name}' as dataframe `{var}` — {data.shape[0]} rows, "
                     f"columns: {list(data.columns)}")
        if not vectorstore.already_indexed(file_id):
            n = vectorstore.add_chunks(data, file_id)
        else:
            n = len(data)
        return f"Indexed '{name}' — {n} chunks now searchable via search_docs."

    def _run_python(self, code: str) -> str:
        outcome = sandbox.run_code(code, self.dataframes)
        if not outcome["ok"]:
            return f"Error:\n{outcome['error']}"
        if outcome.get("chart"):
            self.last_chart = outcome["chart"]
        parts = []
        if outcome.get("stdout"):
            parts.append(outcome["stdout"])
        if outcome.get("result") is not None:
            parts.append(f"result = {outcome['result']!r}")
        if outcome.get("chart"):
            parts.append(f"[chart saved to {outcome['chart']}]")
        return "\n".join(parts) or "(ran with no output — did you forget to set `result`?)"

    def _search_docs(self, query: str, top_k: int = 5) -> str:
        hits = vectorstore.search(query, top_k=top_k)
        if not hits:
            return "No indexed documents match that query."
        return "\n\n".join(f"[{h['source']}] {h['text']}" for h in hits)

    _DISPATCH = {
        "list_drive_files": "_list_drive_files",
        "load_file": "_load_file",
        "run_python": "_run_python",
        "search_docs": "_search_docs",
    }

    def chat(self, user_message: str) -> dict:
        import json

        self.last_chart = None
        self.messages.append({"role": "user", "content": user_message})

        while True:
            response = litellm.completion(
                model=self.model,
                messages=self.messages,
                tools=TOOLS,
            )
            message = response.choices[0].message
            self.messages.append(message.model_dump())

            if not message.tool_calls:
                return {"text": message.content or "", "chart": self.last_chart}

            for call in message.tool_calls:
                method = getattr(self, self._DISPATCH[call.function.name])
                try:
                    args = json.loads(call.function.arguments)
                    output = method(**args)
                except Exception as exc:  # noqa: BLE001 — surfaced to the model, not the user
                    output = f"Tool error: {exc}"
                self.messages.append({"role": "tool", "tool_call_id": call.id, "content": output})
