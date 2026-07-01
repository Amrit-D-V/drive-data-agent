from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from src.agent import MODEL, DriveDataAgent  # noqa: E402

st.set_page_config(page_title="Drive Data Agent")
st.title("Drive Data Agent")
st.caption("Ask questions about whatever's in your Google Drive — spreadsheets, invoices, contracts, decks.")

PRESETS = {
    "Claude (Anthropic)": "claude-sonnet-5",
    "GPT (OpenAI)": "gpt-4o",
    "Gemini (Google)": "gemini/gemini-2.5-flash",
    "Custom / other provider": None,
}

with st.sidebar:
    choice = st.selectbox("LLM provider", list(PRESETS.keys()))
    if PRESETS[choice] is None:
        model = st.text_input(
            "Model id (any litellm-supported id)",
            value=st.session_state.get("model", MODEL),
            help="e.g. nvidia_nim/meta/llama-3.1-70b-instruct, ollama/llama3. Full list: https://docs.litellm.ai/docs/providers",
        )
    else:
        model = PRESETS[choice]
    st.caption("Matching API key must be set in .env.")

if "agent" not in st.session_state or st.session_state.get("model") != model:
    st.session_state.model = model
    st.session_state.agent = DriveDataAgent(model=model)
    st.session_state.history = []

if "history" not in st.session_state:
    st.session_state.history = []

for role, text, chart in st.session_state.history:
    with st.chat_message(role):
        st.write(text)
        if chart:
            st.image(chart)

if prompt := st.chat_input("e.g. \"plot revenue by month from Q2 sales.csv\""):
    st.session_state.history.append(("user", prompt, None))
    with st.chat_message("user"):
        st.write(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            result = st.session_state.agent.chat(prompt)
        st.write(result["text"])
        if result["chart"]:
            st.image(result["chart"])
    st.session_state.history.append(("assistant", result["text"], result["chart"]))
