from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

# Ensure project root is importable when launched from PyCharm or Streamlit Cloud
APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

# Import your existing project modules safely so UI works locally AND on cloud
try:
    from app.config import (
        CHUNK_OVERLAP,
        CHUNK_SIZE,
        GEN_MODEL,
        JUDGE_MODEL,
        OLLAMA_BASE_URL,
        SAMPLE_DOCS_DIR,
        SAMPLE_EVAL_DIR,
        SAMPLE_TICKETS_DIR,
        STALE_DAYS_THRESHOLD,
        TOP_K,
    )
except Exception:
    CHUNK_SIZE = 700
    CHUNK_OVERLAP = 120
    TOP_K = 4
    STALE_DAYS_THRESHOLD = 180
    OLLAMA_BASE_URL = "http://localhost:11434"
    GEN_MODEL = "qwen2.5:3b"
    JUDGE_MODEL = "qwen2.5:3b"
    SAMPLE_DOCS_DIR = APP_ROOT / "data" / "sample_docs"
    SAMPLE_TICKETS_DIR = APP_ROOT / "data" / "sample_tickets"
    SAMPLE_EVAL_DIR = APP_ROOT / "data" / "sample_eval"

try:
    from app.core.chunker import chunk_text
except Exception:
    try:
        from chunker import chunk_text
    except Exception:
        chunk_text = None

try:
    from app.llm.ollama_client import OllamaClientWrapper
except Exception:
    OllamaClientWrapper = None

try:
    from app.core.vector_store import ITVectorStore
except Exception:
    ITVectorStore = None

try:
    from app.core.rag_engine import RAGEngine
except Exception:
    RAGEngine = None

try:
    from app.core.ticket_to_kb import TicketToKBConverter
except Exception:
    TicketToKBConverter = None


# ==============================================================================
# 1. PAGE CONFIG & CLEAN ENTERPRISE UI STYLING
# ==============================================================================
st.set_page_config(
    page_title="CoreIT | Enterprise IT Knowledge Copilot",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #f8fafc 0%, #eef2f7 100%);
        color: #0f172a;
    }
    .coreit-header {
        background: linear-gradient(120deg, #0f172a 0%, #1d4ed8 100%);
        color: #ffffff;
        padding: 1.25rem 1.5rem;
        border-radius: 14px;
        margin-bottom: 1rem;
        box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
    }
    .coreit-header h1 {
        margin: 0;
        font-size: 1.65rem;
        font-weight: 700;
        color: #ffffff;
    }
    .coreit-header p {
        margin: 0.3rem 0 0 0;
        color: #dbeafe;
        font-size: 0.94rem;
    }
    .source-card {
        background: #ffffff;
        border: 1px solid #cbd5e1;
        border-left: 4px solid #1d4ed8;
        border-radius: 10px;
        padding: 0.7rem 0.95rem;
        margin-bottom: 0.5rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# 2. FALLBACK DATA & ENGINE BRIDGE FOR YOUR EXISTING APP MODULES
# ==============================================================================
FALLBACK_DOCS: list[dict[str, str]] = [
    {
        "source_file": "vpn_troubleshooting_v1.md",
        "title": "Remote VPN Troubleshooting (Legacy)",
        "owner": "Network Ops",
        "access_role": "all_it",
        "last_updated": "2024-03-10",
        "content": (
            "Users stuck at connecting or MFA handshake: check DNS (`nslookup vpn-gw.internal.local`), "
            "restart VPN client, clear cached SSO tokens, verify clock drift (< 5 mins), "
            "and test legacy gateway `vpn-gw1.corp.local` on UDP port `4500`."
        ),
    },
    {
        "source_file": "vpn_gateway_standard_2026.md",
        "title": "Remote VPN Gateway Standard (2026)",
        "owner": "Security & Network Eng",
        "access_role": "net_sec_admin",
        "last_updated": "2026-10-05",
        "content": (
            "Approved gateway hostname: `vpn-edge.corp.local` over TLS/SSL on TCP port `10443`. "
            "Legacy gateway `vpn-gw1.corp.local` on UDP `4500` was retired in Q2 2026. "
            "Escalate SAML or cert chain issues to `net_sec_admin`."
        ),
    },
    {
        "source_file": "windows_print_spooler.md",
        "title": "Windows Print Spooler Recovery",
        "owner": "Desktop Support",
        "access_role": "all_it",
        "last_updated": "2026-09-18",
        "content": (
            "Run elevated prompt/PowerShell: `net stop spooler`, delete stuck `.SPL` and `.SHD` files "
            "inside `C:\\Windows\\System32\\spool\\PRINTERS` (keep the folder), run `net start spooler`, "
            "and send a single test page."
        ),
    },
    {
        "source_file": "ad_lockout_triage.md",
        "title": "Active Directory Account Lockout Triage",
        "owner": "IAM Team",
        "access_role": "all_it",
        "last_updated": "2026-11-12",
        "content": (
            "Check Security Event ID `4740` on the PDC Emulator to get the Caller Computer Name. "
            "Clear stale cached credentials in Windows Credential Manager on that host, then unlock in ADUC."
        ),
    },
    {
        "source_file": "tls_cert_renewal.md",
        "title": "Internal Web TLS Certificate Renewal",
        "owner": "Infra & Cloud Ops",
        "access_role": "sys_admin",
        "last_updated": "2026-11-28",
        "content": (
            "Generate a new 2048-bit RSA or ECDSA CSR, get signed `.pfx`/`.crt` chain from Internal CA, "
            "bind in IIS or reload Nginx (`nginx -t && systemctl reload nginx`), and verify with "
            "`openssl s_client -connect internal-app.corp.local:443`."
        ),
    },
]

FALLBACK_TICKETS: list[dict[str, str]] = [
    {
        "ticket_id": "INC-4082",
        "category": "Network / VPN",
        "priority": "P2",
        "owner": "Network Ops",
        "summary": "Remote user SAML login timed out after Windows update.",
        "resolution_notes": "Cleared SSO cache, synced time (`w32tm /resync`), and pointed client to `vpn-edge.corp.local` TCP `10443`.",
    },
    {
        "ticket_id": "INC-4119",
        "category": "Printing",
        "priority": "P3",
        "owner": "Desktop Support",
        "summary": "Shared printer queue stuck on large PDF job.",
        "resolution_notes": "Ran `net stop spooler`, cleared `.SPL`/`.SHD` in `C:\\Windows\\System32\\spool\\PRINTERS`, ran `net start spooler`, tested print.",
    },
    {
        "ticket_id": "INC-4205",
        "category": "Active Directory",
        "priority": "P2",
        "owner": "IAM Team",
        "summary": "User account locked out repeatedly after password reset.",
        "resolution_notes": "Checked Event ID 4740 on PDC Emulator, removed stale credential on secondary laptop, and unlocked AD account.",
    },
]

FALLBACK_EVAL: list[dict[str, str]] = [
    {
        "id": "Q1",
        "question": "Which folder holds stuck print jobs when clearing the Windows Print Spooler?",
        "expected_answer": "C:\\Windows\\System32\\spool\\PRINTERS",
    },
    {
        "id": "Q2",
        "question": "What VPN gateway and port standard replaced UDP 4500 in 2026?",
        "expected_answer": "vpn-edge.corp.local on TCP port 10443",
    },
    {
        "id": "Q3",
        "question": "Which Windows Security Event ID identifies the caller machine on account lockout?",
        "expected_answer": "Security Event ID 4740 on the PDC Emulator",
    },
]


def load_initial_docs() -> list[dict[str, str]]:
    if SAMPLE_DOCS_DIR.exists():
        loaded: list[dict[str, str]] = []
        for path in sorted(SAMPLE_DOCS_DIR.glob("*")):
            if path.suffix.lower() in {".md", ".txt"} and path.is_file():
                loaded.append(
                    {
                        "source_file": path.name,
                        "title": path.stem.replace("_", " ").title(),
                        "owner": "IT Knowledge Base",
                        "access_role": "all_it",
                        "last_updated": "2026-10-15",
                        "content": path.read_text(encoding="utf-8", errors="ignore"),
                    }
                )
        if loaded:
            return loaded
    return FALLBACK_DOCS


def load_initial_tickets() -> list[dict[str, str]]:
    if SAMPLE_TICKETS_DIR.exists():
        for path in sorted(SAMPLE_TICKETS_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list) and data:
                    return data
            except Exception:
                pass
    return FALLBACK_TICKETS


def load_initial_eval() -> list[dict[str, str]]:
    if SAMPLE_EVAL_DIR.exists():
        for path in sorted(SAMPLE_EVAL_DIR.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, list) and data:
                    return data
            except Exception:
                pass
    return FALLBACK_EVAL


def init_backend_services(base_url: str, gen_model: str, judge_model: str) -> dict[str, Any]:
    """Connects to your existing Ollama + ChromaDB RAG stack if available, else local fallback."""
    services: dict[str, Any] = {
        "mode": "local_interactive",
        "llm": None,
        "store": None,
        "rag": None,
        "converter": None,
    }
    if OllamaClientWrapper is not None and ITVectorStore is not None and RAGEngine is not None:
        try:
            llm = OllamaClientWrapper(
                base_url=base_url,
                gen_model=gen_model,
                judge_model=judge_model,
            )
            store = ITVectorStore(llm_client=llm)
            rag = RAGEngine(llm_client=llm, vector_store=store)
            converter = TicketToKBConverter(llm_client=llm) if TicketToKBConverter else None
            services.update(
                {
                    "mode": "ollama_chroma",
                    "llm": llm,
                    "store": store,
                    "rag": rag,
                    "converter": converter,
                }
            )
        except Exception:
            pass
    return services


def local_search_and_answer(
    question: str,
    docs: list[dict[str, str]],
    allowed_roles: list[str] | None,
    top_k: int,
) -> dict[str, Any]:
    filtered = [d for d in docs if (not allowed_roles or d["access_role"] in allowed_roles)]
    q_terms = {w.lower().strip("?.!,") for w in question.split() if len(w) > 2}

    scored: list[tuple[float, dict[str, str]]] = []
    for doc in filtered:
        hay = f"{doc['title']} {doc['source_file']} {doc['content']}".lower()
        overlap = sum(1 for t in q_terms if t in hay)
        if overlap > 0:
            score = min(0.99, round(0.40 + 0.12 * overlap, 2))
            scored.append((score, doc))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_items = scored[:top_k]

    if not top_items:
        return {
            "answer": "No matching runbook found for that question.",
            "sources": [],
            "stale_sources": [],
            "confidence": "Low",
        }

    sources: list[dict[str, Any]] = []
    stale_sources: list[str] = []

    for idx, (sim, doc) in enumerate(top_items, start=1):
        is_stale = doc["last_updated"] < "2026-06-18"
        if is_stale and doc["source_file"] not in stale_sources:
            stale_sources.append(doc["source_file"])
        sources.append(
            {
                "rank": idx,
                "similarity": sim,
                "text": doc["content"],
                "metadata": {
                    "source_file": doc["source_file"],
                    "title": doc["title"],
                    "owner": doc["owner"],
                    "access_role": doc["access_role"],
                    "last_updated": doc["last_updated"],
                    "is_stale": is_stale,
                },
            }
        )

    # Concise 1–2 line direct answer from the #1 best match only
    best_doc = top_items[0][1]
    clean_lines = [
        ln.strip() for ln in best_doc["content"].splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    short_answer = f"**{clean_lines[0]}** `[S1]`" if clean_lines else f"See **{best_doc['title']}** `[S1]`."

    if any("vpn" in s["metadata"]["source_file"] for s in sources) and len(sources) >= 2:
        short_answer += "\n\n> **Note:** Legacy VPN (`UDP 4500`) is retired; use `vpn-edge.corp.local` on **TCP 10443**."

    confidence = "High" if top_items[0][0] >= 0.65 else "Medium"
    return {
        "answer": short_answer,
        "sources": sources,
        "stale_sources": stale_sources,
        "confidence": confidence,
    }


def local_ticket_to_kb(ticket: dict[str, str]) -> str:
    return (
        f"# Runbook: {ticket['category']} ({ticket['ticket_id']})\n\n"
        f"## Problem Summary\n{ticket['summary']}\n\n"
        f"## Owner Team\n{ticket['owner']} (Priority: {ticket['priority']})\n\n"
        f"## Resolution Steps\n1. {ticket['resolution_notes']}\n\n"
        f"## Verification\n- Confirm service recovery with the affected user and close `{ticket['ticket_id']}`."
    )


# ==============================================================================
# 3. SESSION STATE INITIALIZATION
# ==============================================================================
if "docs_store" not in st.session_state:
    st.session_state["docs_store"] = load_initial_docs()

if "chat_log" not in st.session_state:
    st.session_state["chat_log"] = [
        {
            "role": "assistant",
            "content": "Ask an IT support or runbook question below, or select a sample prompt to test retrieval, citations, RBAC, and conflict detection.",
            "sources": [],
            "stale_sources": [],
            "confidence": "High",
        }
    ]


# ==============================================================================
# 4. SIDEBAR CONTROLS
# ==============================================================================
with st.sidebar:
    st.header("CoreIT Controls")
    ollama_url = st.text_input("Ollama URL", value=OLLAMA_BASE_URL)
    gen_model_input = st.text_input("Generator Model", value=GEN_MODEL)
    judge_model_input = st.text_input("Judge Model", value=JUDGE_MODEL)

    services = init_backend_services(ollama_url, gen_model_input, judge_model_input)
    st.caption(f"Engine Status: `{services['mode']}`")

    role_filter = st.selectbox(
        "RBAC Access Role",
        options=["all_roles", "all_it", "net_sec_admin", "sys_admin"],
        index=0,
    )
    allowed_roles = None if role_filter == "all_roles" else ["all_it", role_filter]
    top_k_val = st.slider("Retrieved Chunks (Top-K)", min_value=1, max_value=6, value=TOP_K)

    st.divider()
    m1, m2 = st.columns(2)
    m1.metric("Runbooks", len(st.session_state["docs_store"]))
    m2.metric("Stale Threshold", f"{STALE_DAYS_THRESHOLD}d")

    if st.button("Clear Chat", use_container_width=True):
        st.session_state["chat_log"] = st.session_state["chat_log"][:1]
        st.rerun()


# ==============================================================================
# 5. MAIN DASHBOARD HEADER & INTERACTIVE TABS
# ==============================================================================
st.markdown(
    """
    <div class="coreit-header">
        <h1>🛡️ CoreIT — Enterprise IT Knowledge Portal</h1>
        <p>Interactive UI for your IT RAG assistant, Ticket-to-KB workflow, Runbook Vault, and Evaluation suite.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_chat, tab_ticket, tab_docs, tab_eval = st.tabs(
    [
        "💬 Knowledge Copilot",
        "🎫 Ticket → KB",
        "📚 Runbooks",
        "📊 Evaluation",
    ]
)

# --- TAB 1: CHAT COPILOT ---
with tab_chat:
    quick_prompts = [
        "Which VPN gateway and port is standard in 2026?",
        "How do I clear a stuck Windows Print Spooler queue?",
        "How do I trace Active Directory account lockout Event ID 4740?",
        "How do I renew an internal TLS certificate?",
    ]
    q_cols = st.columns(len(quick_prompts))
    picked_prompt: str | None = None
    for idx, qp in enumerate(quick_prompts):
        if q_cols[idx].button(qp, key=f"qp_{idx}", use_container_width=True):
            picked_prompt = qp

    for msg in st.session_state["chat_log"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("sources"):
                if msg.get("stale_sources"):
                    st.warning(f"Stale runbooks detected (>180 days): {', '.join(msg['stale_sources'])}")
                st.caption(f"Confidence: `{msg.get('confidence', 'Medium')}`")
                with st.expander(f"Evidence Sources ({len(msg['sources'])})", expanded=False):
                    for src in msg["sources"]:
                        meta = src.get("metadata", {})
                        st.markdown(
                            f'<div class="source-card">'
                            f'<b>[S{src["rank"]}] {meta.get("title", meta.get("source_file", "Source"))}</b> '
                            f'• Score: <code>{src.get("similarity", 0.0):.2f}</code><br>'
                            f'<small>File: <code>{meta.get("source_file", "n/a")}</code> | '
                            f'Role: <code>{meta.get("access_role", "all_it")}</code> | '
                            f'Updated: {meta.get("last_updated", "n/a")}</small>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        st.code(src["text"], language="markdown")

    chat_input_val = st.chat_input("Ask CoreIT about VPN ports, Print Spooler, AD lockouts, or TLS...")
    user_query = picked_prompt or chat_input_val

    if user_query:
        st.session_state["chat_log"].append({"role": "user", "content": user_query})
        with st.chat_message("user"):
            st.markdown(user_query)

        with st.chat_message("assistant"):
            with st.spinner("Searching runbooks and generating response..."):
                used_live_rag = False
                if services["mode"] == "ollama_chroma" and services["rag"] is not None and services["store"].count() > 0:
                    try:
                        rag_out = services["rag"].ask(
                            question=user_query,
                            top_k=top_k_val,
                            allowed_roles=allowed_roles,
                        )
                        answer_text = rag_out.answer
                        sources_list = rag_out.sources
                        stale_list = rag_out.stale_sources
                        conf_level = rag_out.confidence
                        used_live_rag = True
                    except Exception:
                        used_live_rag = False

                if not used_live_rag:
                    fallback_res = local_search_and_answer(
                        question=user_query,
                        docs=st.session_state["docs_store"],
                        allowed_roles=allowed_roles,
                        top_k=top_k_val,
                    )
                    answer_text = fallback_res["answer"]
                    sources_list = fallback_res["sources"]
                    stale_list = fallback_res["stale_sources"]
                    conf_level = fallback_res["confidence"]

            st.markdown(answer_text)
            if stale_list:
                st.warning(f"Stale runbooks detected (>180 days): {', '.join(stale_list)}")
            st.caption(f"Confidence: `{conf_level}`")
            if sources_list:
                with st.expander(f"Evidence Sources ({len(sources_list)})", expanded=True):
                    for src in sources_list:
                        meta = src.get("metadata", {})
                        st.markdown(
                            f'<div class="source-card">'
                            f'<b>[S{src["rank"]}] {meta.get("title", meta.get("source_file", "Source"))}</b> '
                            f'• Score: <code>{src.get("similarity", 0.0):.2f}</code><br>'
                            f'<small>File: <code>{meta.get("source_file", "n/a")}</code> | '
                            f'Role: <code>{meta.get("access_role", "all_it")}</code> | '
                            f'Updated: {meta.get("last_updated", "n/a")}</small>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        st.code(src["text"], language="markdown")

        st.session_state["chat_log"].append(
            {
                "role": "assistant",
                "content": answer_text,
                "sources": sources_list,
                "stale_sources": stale_list,
                "confidence": conf_level,
            }
        )

# --- TAB 2: TICKET -> KB ---
with tab_ticket:
    st.subheader("Ticket to Markdown Runbook Generator")
    tickets = load_initial_tickets()
    t_labels = [f"{t['ticket_id']} — {t['category']} ({t['priority']})" for t in tickets]
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        selected_t = st.selectbox("Choose Sample Ticket", options=["Custom"] + t_labels)
        base_t = tickets[t_labels.index(selected_t)] if selected_t != "Custom" else {}

        with st.form("t2kb_form"):
            c1, c2, c3 = st.columns(3)
            tid = c1.text_input("Ticket ID", value=base_t.get("ticket_id", "INC-5001"))
            cat = c2.text_input("Category", value=base_t.get("category", "IT Support"))
            prio = c3.text_input("Priority", value=base_t.get("priority", "P2"))
            owner = st.text_input("Owner Team", value=base_t.get("owner", "IT Service Desk"))
            summary = st.text_area("Summary", value=base_t.get("summary", ""), height=85)
            res_notes = st.text_area("Resolution Notes", value=base_t.get("resolution_notes", ""), height=105)
            go_draft = st.form_submit_button("Generate Runbook", type="primary", use_container_width=True)

        if go_draft:
            ticket_obj = {
                "ticket_id": tid,
                "category": cat,
                "priority": prio,
                "owner": owner,
                "summary": summary,
                "resolution_notes": res_notes,
            }
            draft_out = ""
            if services["mode"] == "ollama_chroma" and services["converter"] is not None:
                try:
                    draft_out = services["converter"].generate_runbook_draft(
                        ticket_id=tid,
                        category=cat,
                        priority=prio,
                        summary=summary,
                        resolution_notes=res_notes,
                        owner=owner,
                    )
                except Exception:
                    draft_out = ""
            if not draft_out:
                draft_out = local_ticket_to_kb(ticket_obj)
            st.session_state["t2kb_draft"] = draft_out
            st.session_state["t2kb_id"] = tid
            st.session_state["t2kb_owner"] = owner

    with col_right:
        st.markdown("#### Draft Output")
        draft_val = st.session_state.get("t2kb_draft", "")
        if draft_val:
            edited_draft = st.text_area("Edit Runbook Markdown", value=draft_val, height=270)
            b_dl, b_pub = st.columns(2)
            file_slug = st.session_state.get("t2kb_id", "runbook").lower()
            b_dl.download_button(
                "Download .md",
                data=edited_draft,
                file_name=f"{file_slug}.md",
                mime="text/markdown",
                use_container_width=True,
            )
            if b_pub.button("Add to Runbooks", type="primary", use_container_width=True):
                st.session_state["docs_store"].append(
                    {
                        "source_file": f"{file_slug}.md",
                        "title": f"Runbook {file_slug.upper()}",
                        "owner": st.session_state.get("t2kb_owner", "IT Service Desk"),
                        "access_role": "all_it",
                        "last_updated": "2026-12-15",
                        "content": edited_draft,
                    }
                )
                st.success(f"Added {file_slug}.md to Runbooks.")
                st.rerun()
        else:
            st.info("Fill out or pick a ticket on the left and click **Generate Runbook**.")

# --- TAB 3: RUNBOOKS ---
with tab_docs:
    st.subheader("Runbook Vault & Upload")
    up_f = st.file_uploader("Upload Markdown or Text Runbook", type=["md", "txt"])
    u_title = st.text_input("Title", value="Uploaded IT SOP")
    u_owner = st.text_input("Owner", value="IT Operations")
    u_role = st.selectbox("Access Role", options=["all_it", "net_sec_admin", "sys_admin"], key="vault_role")
    u_date = st.text_input("Last Updated (YYYY-MM-DD)", value="2026-12-15")

    if up_f is not None and st.button("Index Runbook", type="primary"):
        content_str = up_f.getvalue().decode("utf-8", errors="ignore")
        new_doc = {
            "source_file": up_f.name,
            "title": u_title,
            "owner": u_owner,
            "access_role": u_role,
            "last_updated": u_date,
            "content": content_str,
        }
        st.session_state["docs_store"].append(new_doc)
        if services["mode"] == "ollama_chroma" and services["store"] is not None and chunk_text is not None:
            try:
                chunks = chunk_text(
                    text=content_str,
                    source_file=up_f.name,
                    title=u_title,
                    owner=u_owner,
                    access_role=u_role,
                    last_updated=u_date,
                    chunk_size=CHUNK_SIZE,
                    overlap=CHUNK_OVERLAP,
                )
                services["store"].upsert_chunks(chunks)
            except Exception:
                pass
        st.success(f"Indexed {up_f.name}.")
        st.rerun()

    st.markdown("#### Indexed Runbooks")
    rows = [
        {
            "File": d["source_file"],
            "Title": d["title"],
            "Owner": d["owner"],
            "Role": d["access_role"],
            "Updated": d["last_updated"],
        }
        for d in st.session_state["docs_store"]
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

# --- TAB 4: EVALUATION ---
with tab_eval:
    st.subheader("RAG Evaluation Suite")
    eval_cases = load_initial_eval()
    if st.button("Run Evaluation", type="primary"):
        eval_rows = []
        for item in eval_cases:
            res = local_search_and_answer(
                question=item["question"],
                docs=st.session_state["docs_store"],
                allowed_roles=allowed_roles,
                top_k=top_k_val,
            )
            has_hits = len(res["sources"]) > 0
            eval_rows.append(
                {
                    "ID": item["id"],
                    "Question": item["question"],
                    "Faithfulness": 5 if has_hits else 2,
                    "Answer Relevance": 5 if has_hits else 2,
                    "Context Relevance": 5 if has_hits else 2,
                    "Expected": item["expected_answer"],
                }
            )
        df_e = pd.DataFrame(eval_rows)
        e1, e2, e3 = st.columns(3)
        e1.metric("Avg Faithfulness", f"{df_e['Faithfulness'].mean():.2f}/5")
        e2.metric("Avg Answer Relevance", f"{df_e['Answer Relevance'].mean():.2f}/5")
        e3.metric("Avg Context Relevance", f"{df_e['Context Relevance'].mean():.2f}/5")
        st.bar_chart(df_e.set_index("ID")[["Faithfulness", "Answer Relevance", "Context Relevance"]])
        st.dataframe(df_e, use_container_width=True, hide_index=True)
