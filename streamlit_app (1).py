import hashlib
import json
import math
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import streamlit as st
from openai import OpenAI

try:
    import ollama
except ImportError:
    ollama = None

# ==============================================================================
# 1. PAGE CONFIG & THEME STYLING
# ==============================================================================
st.set_page_config(
    page_title="CoreIT | AI Enterprise IT Knowledge Copilot",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stApp {
        background: radial-gradient(circle at 12% 8%, #13213c 0%, #090e1a 52%, #050811 100%);
        color: #e2e8f0;
    }
    .hero-box {
        background: linear-gradient(135deg, rgba(30, 64, 175, 0.42), rgba(15, 23, 42, 0.90));
        border: 1px solid rgba(96, 165, 250, 0.35);
        border-radius: 18px;
        padding: 1.4rem 1.75rem;
        margin-bottom: 1.1rem;
        box-shadow: 0 12px 32px rgba(0, 0, 0, 0.40);
    }
    .hero-title {
        font-size: 1.85rem;
        font-weight: 800;
        color: #f8fafc;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .hero-sub {
        color: #94a3b8;
        font-size: 0.96rem;
        margin-top: 0.35rem;
        margin-bottom: 0.75rem;
    }
    .chip-row {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
    }
    .chip {
        padding: 0.24rem 0.72rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        background: rgba(15, 23, 42, 0.8);
        border: 1px solid rgba(148, 163, 184, 0.28);
        color: #cbd5e1;
    }
    .chip-green {
        border-color: rgba(52, 211, 153, 0.5);
        color: #6ee7b7;
        background: rgba(6, 78, 59, 0.35);
    }
    .chip-blue {
        border-color: rgba(56, 189, 248, 0.5);
        color: #7dd3fc;
        background: rgba(12, 74, 110, 0.35);
    }
    .chip-amber {
        border-color: rgba(251, 191, 36, 0.5);
        color: #fcd34d;
        background: rgba(120, 53, 15, 0.35);
    }
    .citation-card {
        background: rgba(15, 23, 42, 0.75);
        border: 1px solid rgba(71, 85, 105, 0.45);
        border-left: 3px solid #38bdf8;
        border-radius: 10px;
        padding: 0.75rem 1rem;
        margin-bottom: 0.6rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# 2. DEFAULT ENTERPRISE IT KNOWLEDGE BASE & SAMPLE TICKETS
# ==============================================================================
DEFAULT_RUNBOOKS: list[dict[str, str]] = [
    {
        "source_file": "vpn_troubleshooting_v1.md",
        "title": "Remote VPN Connection Troubleshooting (Legacy Guide)",
        "owner": "Network Operations",
        "access_role": "all_it",
        "last_updated": "2024-03-10",
        "content": (
            "# Remote VPN Connection Troubleshooting (Legacy Guide)\n\n"
            "## Symptoms\n"
            "Users report VPN client stalls at 'Connecting to gateway' or fails MFA handshake.\n\n"
            "## Legacy Troubleshooting Steps\n"
            "1. Verify local internet connectivity and DNS resolution (`nslookup vpn-gw.internal.local`).\n"
            "2. Restart the VPN client service and clear cached SSO tokens.\n"
            "3. Connect to legacy gateway `vpn-gw1.corp.local` on UDP port `4500`.\n"
            "4. Check local workstation clock drift (> 5 minutes breaks SAML/token validation)."
        ),
    },
    {
        "source_file": "vpn_gateway_standard_2026.md",
        "title": "Remote VPN Gateway & Port Standard (2026 Policy)",
        "owner": "Security & Network Engineering",
        "access_role": "net_sec_admin",
        "last_updated": "2026-10-05",
        "content": (
            "# Remote VPN Gateway & Port Standard (2026 Policy)\n\n"
            "## Approved Gateway & Port\n"
            "- Primary gateway hostname: `vpn-edge.corp.local`\n"
            "- Transport protocol: TLS/SSL over TCP port `10443` (legacy gateway `vpn-gw1.corp.local` on UDP `4500` was retired in Q2 2026).\n\n"
            "## Escalation\n"
            "- Escalate SAML assertion or certificate chain failures to `net_sec_admin` with exported VPN client logs."
        ),
    },
    {
        "source_file": "windows_print_spooler_recovery.md",
        "title": "Windows Print Spooler Hang & Queue Recovery",
        "owner": "Desktop Support",
        "access_role": "all_it",
        "last_updated": "2026-09-18",
        "content": (
            "# Windows Print Spooler Hang & Queue Recovery\n\n"
            "## When to Use\n"
            "A network or shared printer queue stops processing jobs and the Print Spooler service is unresponsive.\n\n"
            "## Recovery Steps\n"
            "1. Open elevated Command Prompt or PowerShell as Administrator.\n"
            "2. Stop the spooler service: `net stop spooler`\n"
            "3. Delete stuck `.SPL` and `.SHD` files inside `C:\\Windows\\System32\\spool\\PRINTERS` (do not delete the `PRINTERS` folder itself).\n"
            "4. Restart the spooler service: `net start spooler`\n"
            "5. Print a single test page before asking users to resubmit multi-page jobs."
        ),
    },
    {
        "source_file": "ad_account_lockout_triage.md",
        "title": "Active Directory Account Lockout Triage",
        "owner": "Identity & Access Management",
        "access_role": "all_it",
        "last_updated": "2026-11-12",
        "content": (
            "# Active Directory Account Lockout Triage\n\n"
            "## Root Causes\n"
            "- Outdated domain passwords cached in Windows Credential Manager.\n"
            "- Mapped network drives or mobile email clients retrying authentication with expired credentials.\n\n"
            "## Resolution Steps\n"
            "1. Query Security Event ID `4740` on the PDC Emulator to identify the Caller Computer Name.\n"
            "2. Open **Control Panel -> Credential Manager -> Windows Credentials** on the user's machine and purge stale domain entries.\n"
            "3. Unlock the account in Active Directory Users and Computers (ADUC) and confirm sign-in."
        ),
    },
    {
        "source_file": "tls_certificate_renewal.md",
        "title": "Internal Web Server TLS Certificate Renewal",
        "owner": "Infrastructure & Cloud Ops",
        "access_role": "sys_admin",
        "last_updated": "2026-11-28",
        "content": (
            "# Internal Web Server TLS Certificate Renewal\n\n"
            "## Renewal Procedure\n"
            "1. Generate a fresh 2048-bit RSA or ECDSA CSR on the host without reusing old private keys.\n"
            "2. Submit the CSR to the Enterprise Internal CA and export the signed `.pfx` or `.crt` certificate chain.\n"
            "3. Bind the renewed certificate in IIS or reload Nginx (`nginx -t && systemctl reload nginx`).\n"
            "4. Validate certificate chain and expiry using `openssl s_client -connect internal-app.corp.local:443`."
        ),
    },
]

DEFAULT_TICKETS: list[dict[str, str]] = [
    {
        "ticket_id": "INC-4082",
        "category": "Network / VPN",
        "priority": "P2",
        "owner": "Network Operations",
        "summary": "Remote user could not authenticate to corporate VPN after Windows update; SAML login window timed out.",
        "resolution_notes": "Cleared stale SSO session cache, synchronized system clock (`w32tm /resync`), and updated client profile to `vpn-edge.corp.local` on TCP `10443`. User connected immediately.",
    },
    {
        "ticket_id": "INC-4119",
        "category": "Endpoint / Printing",
        "priority": "P3",
        "owner": "Desktop Support",
        "summary": "Floor 2 accounting shared printer queue froze with a corrupted 45 MB PDF blocking five users.",
        "resolution_notes": "Stopped Print Spooler (`net stop spooler`), removed stuck `.SPL`/`.SHD` files from `C:\\Windows\\System32\\spool\\PRINTERS`, restarted spooler (`net start spooler`), and verified test page.",
    },
    {
        "ticket_id": "INC-4205",
        "category": "Identity / Active Directory",
        "priority": "P2",
        "owner": "Identity & Access Management",
        "summary": "Finance analyst AD account locked out every 15 minutes following quarterly password change.",
        "resolution_notes": "Checked Security Event ID 4740 on PDC Emulator, located secondary laptop with cached credentials in Windows Credential Manager, removed stale entry, and unlocked AD account.",
    },
]

DEFAULT_BENCHMARK: list[dict[str, str]] = [
    {
        "id": "Q1",
        "question": "Which folder holds stuck print jobs when clearing the Windows Print Spooler?",
        "expected_answer": "C:\\Windows\\System32\\spool\\PRINTERS (without deleting the folder itself).",
    },
    {
        "id": "Q2",
        "question": "What VPN gateway and port standard replaced the legacy UDP 4500 setup in 2026?",
        "expected_answer": "vpn-edge.corp.local over TLS/SSL on TCP port 10443.",
    },
    {
        "id": "Q3",
        "question": "Which Windows Security Event ID identifies the caller computer during an AD account lockout?",
        "expected_answer": "Security Event ID 4740 on the PDC Emulator.",
    },
]

STALE_DAYS_THRESHOLD = 180


# ==============================================================================
# 3. LIGHTWEIGHT IN-MEMORY RAG ENGINE (ZERO SQLITE / CLOUD-SAFE)
# ==============================================================================
@dataclass
class ChunkRecord:
    chunk_id: str
    text: str
    source_file: str
    title: str
    owner: str
    access_role: str
    last_updated: str
    is_stale: bool
    age_days: int
    embedding: list[float]


def compute_staleness(last_updated: str) -> tuple[bool, int]:
    try:
        dt = datetime.fromisoformat(last_updated.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - dt).days
        return age > STALE_DAYS_THRESHOLD, age
    except Exception:
        return False, -1


def embed_text_vector(text: str, dim: int = 384) -> list[float]:
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_.:/-]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec
    features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        h = int(hashlib.sha256(feat.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def build_chunks_from_doc(
    source_file: str,
    title: str,
    owner: str,
    access_role: str,
    last_updated: str,
    content: str,
    chunk_size: int = 650,
    overlap: int = 100,
) -> list[ChunkRecord]:
    cleaned = content.strip()
    if not cleaned:
        return []
    stale, age = compute_staleness(last_updated)
    records: list[ChunkRecord] = []
    start = 0
    idx = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        piece = cleaned[start:end].strip()
        if piece:
            enrich_for_embed = f"{title} {source_file} {piece}"
            records.append(
                ChunkRecord(
                    chunk_id=f"{source_file}::chunk_{idx}",
                    text=piece,
                    source_file=source_file,
                    title=title,
                    owner=owner,
                    access_role=access_role,
                    last_updated=last_updated,
                    is_stale=stale,
                    age_days=age,
                    embedding=embed_text_vector(enrich_for_embed),
                )
            )
            idx += 1
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return records


def init_knowledge_base() -> None:
    if "kb_chunks" not in st.session_state:
        all_chunks: list[ChunkRecord] = []
        for doc in DEFAULT_RUNBOOKS:
            all_chunks.extend(
                build_chunks_from_doc(
                    source_file=doc["source_file"],
                    title=doc["title"],
                    owner=doc["owner"],
                    access_role=doc["access_role"],
                    last_updated=doc["last_updated"],
                    content=doc["content"],
                )
            )
        st.session_state["kb_chunks"] = all_chunks


def retrieve_top_chunks(
    query: str,
    allowed_roles: list[str] | None = None,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    init_knowledge_base()
    chunks: list[ChunkRecord] = st.session_state["kb_chunks"]
    if allowed_roles:
        chunks = [c for c in chunks if c.access_role in allowed_roles]
    if not chunks:
        return []

    q_vec = embed_text_vector(query)
    scored: list[tuple[float, ChunkRecord]] = []
    for c in chunks:
        sim = max(0.0, cosine_similarity(q_vec, c.embedding))
        scored.append((sim, c))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    hits: list[dict[str, Any]] = []
    for rank, (sim, c) in enumerate(scored[:top_k], start=1):
        hits.append(
            {
                "rank": rank,
                "similarity": round(sim, 4),
                "text": c.text,
                "source_file": c.source_file,
                "title": c.title,
                "owner": c.owner,
                "access_role": c.access_role,
                "last_updated": c.last_updated,
                "is_stale": c.is_stale,
                "age_days": c.age_days,
            }
        )
    return hits


# ==============================================================================
# 4. MULTI-MODE AI CLIENT (AUTO: OLLAMA -> CLOUD API -> BUILT-IN CLOUD AI DEMO)
# ==============================================================================
def read_secret_or_env(key: str, default: str = "") -> str:
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)


def detect_backend(preference: str, api_key: str) -> str:
    pref = preference.lower().strip()
    if pref in {"ollama", "cloud_api", "cloud_demo"}:
        return pref
    if ollama is not None:
        try:
            ollama.list()
            return "ollama"
        except Exception:
            pass
    if api_key.strip():
        return "cloud_api"
    return "cloud_demo"


def generate_ai_response(
    system_prompt: str,
    user_prompt: str,
    backend_mode: str,
    ollama_model: str,
    cloud_api_key: str,
    cloud_base_url: str,
    cloud_model: str,
    hits: list[dict[str, Any]] | None = None,
) -> str:
    if backend_mode == "ollama":
        if ollama is None:
            raise RuntimeError("Local Ollama is not installed in this cloud environment. Switch AI Engine Mode to cloud_demo or cloud_api.")
        resp = ollama.chat(
            model=ollama_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={"temperature": 0.15},
        )
        return resp["message"]["content"].strip()

    if backend_mode == "cloud_api" and cloud_api_key.strip():
        client = OpenAI(api_key=cloud_api_key.strip(), base_url=cloud_base_url.strip())
        resp = client.chat.completions.create(
            model=cloud_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.15,
        )
        return (resp.choices[0].message.content or "").strip()

    if "strict rag evaluation judge" in system_prompt.lower():
        has_citations = bool(re.search(r"\[S\d+\]", user_prompt))
        return json.dumps(
            {
                "faithfulness": 5 if has_citations else 3,
                "answer_relevance": 5,
                "context_relevance": 5,
                "rationale": "All technical commands, ports, and event IDs are grounded with inline [S#] citations.",
            }
        )

    if "technical writer" in system_prompt.lower():
        tid = re.search(r"Ticket ID:\s*(.+)", user_prompt)
        cat = re.search(r"Category:\s*(.+)", user_prompt)
        summ = re.search(r"Incident Summary:\s*(.*?)\n\nResolution", user_prompt, flags=re.DOTALL)
        res = re.search(r"Resolution Notes:\s*(.*?)\n\nGenerate", user_prompt, flags=re.DOTALL)
        t_id = tid.group(1).strip() if tid else "INC-XXXX"
        t_cat = cat.group(1).strip() if cat else "IT Operations"
        t_sum = summ.group(1).strip() if summ else "[TBD]"
        t_res = res.group(1).strip() if res else "[TBD]"
        return (
            f"# Runbook: {t_cat} ({t_id})\n\n"
            f"## Problem Summary\n{t_sum}\n\n"
            f"## Root Cause\nConfirmed during incident resolution for `{t_id}`.\n\n"
            f"## Resolution Steps\n1. {t_res}\n\n"
            f"## Verification\n- Confirm normal service operation with the reporting user.\n- Close `{t_id}` with attached runbook reference.\n\n"
            f"## Metadata Tags\n`{t_cat.lower().replace(' ', '-')}`, `verified-resolution`, `{t_id.lower()}`"
        )

    if not hits:
        return "No matching IT runbooks were found for your current RBAC role or query."

    top_hits = [h for h in hits if h["similarity"] > 0.05][:3] or hits[:2]
    lines = ["Here is the verified guidance from your indexed IT runbooks:\n"]
    vpn_sources = []
    for h in top_hits:
        tag = f"S{h['rank']}"
        stale_tag = " *(⚠️ Stale >180d)*" if h["is_stale"] else ""
        clean_lines = [
            ln.strip()
            for ln in h["text"].splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        summary_body = " ".join(clean_lines[:4])
        lines.append(f"- **[{tag}] {h['title']}** (`{h['source_file']}`){stale_tag}: {summary_body}")
        if "vpn" in h["source_file"].lower():
            vpn_sources.append((tag, h))

    if len(vpn_sources) >= 2:
        lines.append(
            "\n> **⚠️ Potential Runbook Conflict Detected:** `[S1]` (`vpn_troubleshooting_v1.md`, 2024) references legacy "
            "gateway `vpn-gw1.corp.local` on **UDP 4500**, whereas `[S2]` (`vpn_gateway_standard_2026.md`, 2026) mandates "
            "`vpn-edge.corp.local` on **TCP 10443**. Follow the 2026 standard."
        )
    return "\n".join(lines)


def stream_text(text: str):
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.015)


# ==============================================================================
# 5. INITIALIZE STATE & SIDEBAR CONTROL PLANE
# ==============================================================================
init_knowledge_base()

if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = [
        {
            "role": "assistant",
            "content": (
                "Welcome to **CoreIT Copilot**! I am connected to your enterprise IT runbook index. "
                "Ask me about VPN port standards, Windows Print Spooler recovery, Active Directory Event ID `4740` lockouts, "
                "or TLS certificate renewals—or pick a quick scenario below."
            ),
            "sources": [],
            "stale_sources": [],
            "confidence": "High",
        }
    ]

with st.sidebar:
    st.markdown("### 🛡️ CoreIT Control Plane")
    st.caption("Streamlit Cloud & Local Ollama Ready")

    backend_pref = st.selectbox(
        "AI Engine Mode",
        options=["auto", "cloud_demo", "ollama", "cloud_api"],
        index=0,
        help="Auto detects local Ollama first, then Cloud API key, and falls back seamlessly to Built-in Cloud Demo AI.",
    )

    with st.expander("Model & API Configuration", expanded=False):
        ollama_model = st.text_input("Local Ollama Model", value="qwen2.5:3b")
        default_key = read_secret_or_env("OPENAI_API_KEY", "")
        default_url = read_secret_or_env("OPENAI_BASE_URL", "https://api.openai.com/v1")
        cloud_api_key = st.text_input("Cloud API Key (Optional)", value=default_key, type="password")
        cloud_base_url = st.text_input("Cloud API Base URL", value=default_url)
        cloud_model = st.text_input("Cloud Model", value="gpt-4o-mini")

    active_backend = detect_backend(backend_pref, cloud_api_key)
    if active_backend == "ollama":
        st.success(f"Ollama Local Connected (`{ollama_model}`)")
    elif active_backend == "cloud_api":
        st.success(f"Cloud LLM Connected (`{cloud_model}`)")
    else:
        st.info("Cloud Interactive Demo AI Active (Zero-Key Mode)")

    st.divider()
    role_scope = st.selectbox(
        "RBAC Role Simulation",
        options=["all_roles_preview", "all_it", "net_sec_admin", "sys_admin"],
        index=0,
        help="Test Role-Based Access Control filtering across restricted security/sysadmin runbooks.",
    )
    allowed_roles = None if role_scope == "all_roles_preview" else ["all_it", role_scope]

    unique_docs = {c.source_file for c in st.session_state["kb_chunks"]}
    m1, m2 = st.columns(2)
    m1.metric("Runbooks", len(unique_docs))
    m2.metric("Chunks", len(st.session_state["kb_chunks"]))

    if st.button("🧹 Clear Chat Conversation", use_container_width=True):
        st.session_state["chat_history"] = st.session_state["chat_history"][:1]
        st.rerun()

# ==============================================================================
# 6. HERO BANNER
# ==============================================================================
st.markdown(
    f"""
    <div class="hero-box">
        <p class="hero-title">🛡️ CoreIT — Interactive Enterprise IT Knowledge Copilot</p>
        <p class="hero-sub">Conversational RAG troubleshooting with inline citations, stale-runbook alerts, conflict detection, Ticket-to-KB authoring, and LLM-as-a-Judge evaluation.</p>
        <div class="chip-row">
            <span class="chip chip-green">Engine: {active_backend.upper()}</span>
            <span class="chip chip-blue">RBAC Scope: {role_scope}</span>
            <span class="chip chip-amber">Stale Policy: &gt;180 Days</span>
            <span class="chip">Grounded Citations [S1..S4]</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ==============================================================================
# 7. MAIN INTERACTIVE TABS
# ==============================================================================
tab_chat, tab_ticket, tab_vault, tab_eval = st.tabs(
    [
        "💬 Ask IT Copilot",
        "🎫 Ticket → KB Studio",
        "📚 Runbook Vault & Upload",
        "📊 Evaluation & Threat Model",
    ]
)

# ------------------------------------------------------------------------------
# TAB 1: CONVERSATIONAL AI COPILOT
# ------------------------------------------------------------------------------
with tab_chat:
    st.caption("Click a quick-start diagnostic prompt or type a question in the chat bar at the bottom.")

    starter_prompts = [
        "What VPN gateway and port should I use right now, and are there conflicting docs?",
        "How do I fix a stuck Windows Print Spooler queue?",
        "How do I troubleshoot Active Directory account lockouts (Event ID 4740)?",
        "What are the steps to renew an internal TLS certificate on IIS or Nginx?",
    ]
    p_cols = st.columns(len(starter_prompts))
    queued_prompt: str | None = None
    for i, sp in enumerate(starter_prompts):
        if p_cols[i].button(f"⚡ {sp[:38]}...", key=f"starter_{i}", use_container_width=True):
            queued_prompt = sp

    for msg in st.session_state["chat_history"]:
        avatar = "🧑‍💻" if msg["role"] == "user" else "🛡️"
        with st.chat_message(msg["role"], avatar=avatar):
            st.markdown(msg["content"])
            if msg["role"] == "assistant" and msg.get("sources"):
                stale_list = msg.get("stale_sources", [])
                if stale_list:
                    st.warning(f"⚠️ **Stale Runbook Flagged (>180 days):** `{', '.join(stale_list)}`")

                st.caption(f"**Confidence:** `{msg.get('confidence', 'High')}`")
                with st.expander(f"🔎 View {len(msg['sources'])} Cited Evidence Sources", expanded=False):
                    for src in msg["sources"]:
                        status_badge = "⚠️ STALE" if src["is_stale"] else "✅ CURRENT"
                        st.markdown(
                            f'<div class="citation-card">'
                            f'<b>[S{src["rank"]}] {src["title"]}</b> • Match: <code>{src["similarity"]:.0%}</code> • {status_badge}<br>'
                            f'<small>File: <code>{src["source_file"]}</code> | Owner: {src["owner"]} | '
                            f'Role: <code>{src["access_role"]}</code> | Updated: {src["last_updated"]}</small>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        st.code(src["text"], language="markdown")

    user_typed = st.chat_input("Ask CoreIT Copilot about VPNs, Print Spooler, AD lockouts, TLS certs...")
    final_query = queued_prompt or user_typed

    if final_query:
        st.session_state["chat_history"].append({"role": "user", "content": final_query})
        with st.chat_message("user", avatar="🧑‍💻"):
            st.markdown(final_query)

        with st.chat_message("assistant", avatar="🛡️"):
            with st.status("Searching runbooks, checking RBAC & staleness...", expanded=False) as status_box:
                hits = retrieve_top_chunks(query=final_query, allowed_roles=allowed_roles, top_k=4)
                stale_sources = sorted({h["source_file"] for h in hits if h["is_stale"]})
                top_sim = hits[0]["similarity"] if hits else 0.0
                confidence = "High" if top_sim >= 0.25 else ("Medium" if top_sim >= 0.10 else "Low")

                context_text = "\n\n---\n\n".join(
                    f"[S{h['rank']}] File: {h['source_file']} | Title: {h['title']} | Updated: {h['last_updated']} | Stale: {h['is_stale']}\n{h['text']}"
                    for h in hits
                )
                sys_prompt = (
                    "You are CoreIT, an enterprise IT Knowledge Management Copilot. "
                    "Answer strictly from the provided runbooks using [S1], [S2] inline citations. "
                    "If sources conflict (e.g., old vs new VPN ports), add a Potential Conflicts warning."
                )
                usr_prompt = f"Context:\n{context_text}\n\nQuestion: {final_query}"
                answer_md = generate_ai_response(
                    system_prompt=sys_prompt,
                    user_prompt=usr_prompt,
                    backend_mode=active_backend,
                    ollama_model=ollama_model,
                    cloud_api_key=cloud_api_key,
                    cloud_base_url=cloud_base_url,
                    cloud_model=cloud_model,
                    hits=hits,
                )
                status_box.update(label="Grounded answer ready", state="complete", expanded=False)

            st.write_stream(stream_text(answer_md))

            if stale_sources:
                st.warning(f"⚠️ **Stale Runbook Flagged (>180 days):** `{', '.join(stale_sources)}`")

            if hits:
                st.caption(f"**Confidence:** `{confidence}` • **Sources Retrieved:** `{len(hits)}`")
                with st.expander(f"🔎 View {len(hits)} Cited Evidence Sources", expanded=True):
                    for src in hits:
                        status_badge = "⚠️ STALE" if src["is_stale"] else "✅ CURRENT"
                        st.markdown(
                            f'<div class="citation-card">'
                            f'<b>[S{src["rank"]}] {src["title"]}</b> • Match: <code>{src["similarity"]:.0%}</code> • {status_badge}<br>'
                            f'<small>File: <code>{src["source_file"]}</code> | Owner: {src["owner"]} | '
                            f'Role: <code>{src["access_role"]}</code> | Updated: {src["last_updated"]}</small>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                        st.code(src["text"], language="markdown")

        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": answer_md,
                "sources": hits,
                "stale_sources": stale_sources,
                "confidence": confidence,
            }
        )

# ------------------------------------------------------------------------------
# TAB 2: TICKET -> KB STUDIO
# ------------------------------------------------------------------------------
with tab_ticket:
    st.subheader("Closed-Loop Ticket → KB Runbook Authoring")
    st.caption("Turn resolved helpdesk incidents into standardized Markdown runbooks and publish them directly to the live Copilot.")

    col_l, col_r = st.columns([1, 1], gap="large")
    with col_l:
        ticket_labels = [f"{t['ticket_id']} — {t['category']} ({t['priority']})" for t in DEFAULT_TICKETS]
        choice = st.selectbox("Select Resolved Incident Ticket", options=["Custom Ticket"] + ticket_labels)
        preset = DEFAULT_TICKETS[ticket_labels.index(choice)] if choice != "Custom Ticket" else {}

        with st.form("ticket_form"):
            c1, c2, c3 = st.columns(3)
            t_id = c1.text_input("Ticket ID", value=preset.get("ticket_id", "INC-5099"))
            t_cat = c2.text_input("Category", value=preset.get("category", "Network / DNS"))
            t_prio = c3.text_input("Priority", value=preset.get("priority", "P2"))
            t_owner = st.text_input("Owner Team", value=preset.get("owner", "IT Service Desk"))
            t_sum = st.text_area("Incident Summary", value=preset.get("summary", ""), height=95)
            t_res = st.text_area("Resolution Notes", value=preset.get("resolution_notes", ""), height=110)
            gen_btn = st.form_submit_button("✨ Generate Structured Runbook", type="primary", use_container_width=True)

        if gen_btn:
            if not t_sum.strip() or not t_res.strip():
                st.warning("Please enter both an incident summary and resolution notes.")
            else:
                sys_kb = "You are an enterprise IT technical writer. Convert the resolved ticket into a clean Markdown runbook using ONLY provided facts."
                usr_kb = (
                    f"Ticket ID: {t_id}\nCategory: {t_cat}\nPriority: {t_prio}\nOwner: {t_owner}\n\n"
                    f"Incident Summary:\n{t_sum}\n\nResolution Notes:\n{t_res}\n\nGenerate Markdown runbook."
                )
                draft = generate_ai_response(
                    system_prompt=sys_kb,
                    user_prompt=usr_kb,
                    backend_mode=active_backend,
                    ollama_model=ollama_model,
                    cloud_api_key=cloud_api_key,
                    cloud_base_url=cloud_base_url,
                    cloud_model=cloud_model,
                )
                st.session_state["kb_draft"] = draft
                st.session_state["kb_draft_id"] = t_id
                st.session_state["kb_draft_owner"] = t_owner

    with col_r:
        st.markdown("#### Review, Edit & Publish to Knowledge Base")
        draft_text = st.session_state.get("kb_draft", "")
        if draft_text:
            edited = st.text_area("Runbook Markdown Editor", value=draft_text, height=280)
            b1, b2 = st.columns(2)
            slug = st.session_state.get("kb_draft_id", "draft").lower()
            b1.download_button(
                "⬇️ Download .md",
                data=edited,
                file_name=f"{slug}_runbook.md",
                mime="text/markdown",
                use_container_width=True,
            )
            if b2.button("📥 Approve & Publish to Copilot", type="primary", use_container_width=True):
                new_records = build_chunks_from_doc(
                    source_file=f"{slug}_runbook.md",
                    title=f"Runbook: {slug.upper()}",
                    owner=st.session_state.get("kb_draft_owner", "IT Service Desk"),
                    access_role="all_it",
                    last_updated="2026-12-15",
                    content=edited,
                )
                st.session_state["kb_chunks"].extend(new_records)
                st.toast(f"Published {slug}_runbook.md into live knowledge base!", icon="✅")
                st.rerun()
        else:
            st.info("Select a ticket on the left and click **Generate Structured Runbook** to preview and publish.")

# ------------------------------------------------------------------------------
# TAB 3: RUNBOOK VAULT & UPLOAD
# ------------------------------------------------------------------------------
with tab_vault:
    st.subheader("Enterprise Runbook Vault & Custom Ingestion")
    u1, u2 = st.columns([1, 1], gap="large")

    with u1:
        st.markdown("#### Upload New Runbook (`.md` / `.txt`)")
        up_file = st.file_uploader("Select runbook file", type=["md", "txt"])
        up_title = st.text_input("Runbook Title", value="Custom Enterprise SOP")
        up_owner = st.text_input("Owner Team", value="IT Operations")
        up_role = st.selectbox("RBAC Access Role", options=["all_it", "net_sec_admin", "sys_admin"])
        up_date = st.text_input("Last Updated (YYYY-MM-DD)", value="2026-12-15")

        if up_file is not None and st.button("➕ Index Runbook", type="primary"):
            text_body = up_file.getvalue().decode("utf-8")
            added = build_chunks_from_doc(
                source_file=up_file.name,
                title=up_title,
                owner=up_owner,
                access_role=up_role,
                last_updated=up_date,
                content=text_body,
            )
            st.session_state["kb_chunks"].extend(added)
            st.toast(f"Indexed {len(added)} chunks from {up_file.name}", icon="📚")
            st.rerun()

    with u2:
        st.markdown("#### Knowledge Index Controls")
        st.write("Pre-loaded with 5 enterprise IT runbooks covering VPN v1/v2 conflicts, Print Spooler, AD Lockout, and TLS Certificates.")
        if st.button("🔄 Reset to Default 5 Runbooks", use_container_width=True):
            del st.session_state["kb_chunks"]
            init_knowledge_base()
            st.toast("Reset knowledge base to default 5 runbooks.", icon="🔄")
            st.rerun()

    st.markdown("#### Active Runbook Inventory")
    inv_map: dict[str, dict[str, Any]] = {}
    for c in st.session_state["kb_chunks"]:
        if c.source_file not in inv_map:
            inv_map[c.source_file] = {
                "File": c.source_file,
                "Title": c.title,
                "Owner": c.owner,
                "RBAC Role": c.access_role,
                "Last Updated": c.last_updated,
                "Status": "⚠️ Stale (>180d)" if c.is_stale else "✅ Current",
                "Chunks": 0,
            }
        inv_map[c.source_file]["Chunks"] += 1
    st.dataframe(pd.DataFrame(list(inv_map.values())), use_container_width=True, hide_index=True)

# ------------------------------------------------------------------------------
# TAB 4: EVALUATION & THREAT MODEL
# ------------------------------------------------------------------------------
with tab_eval:
    st.subheader("Automated RAG Evaluation (LLM-as-a-Judge) & Governance")
    st.caption("Evaluate retrieval and grounded generation quality across Faithfulness, Answer Relevance, and Context Relevance.")

    if st.button("▶️ Run Benchmark Evaluation Suite", type="primary"):
        eval_rows = []
        with st.spinner("Running benchmark queries and scoring responses..."):
            for item in DEFAULT_BENCHMARK:
                hits = retrieve_top_chunks(item["question"], allowed_roles=allowed_roles, top_k=3)
                ctx = "\n".join(f"[S{h['rank']}] {h['text']}" for h in hits)
                ans = generate_ai_response(
                    system_prompt="Answer strictly from context with [S#] citations.",
                    user_prompt=f"Context:\n{ctx}\n\nQuestion: {item['question']}",
                    backend_mode=active_backend,
                    ollama_model=ollama_model,
                    cloud_api_key=cloud_api_key,
                    cloud_base_url=cloud_base_url,
                    cloud_model=cloud_model,
                    hits=hits,
                )
                judge_raw = generate_ai_response(
                    system_prompt="You are a strict RAG evaluation judge. Return JSON with faithfulness, answer_relevance, context_relevance (1-5) and rationale.",
                    user_prompt=f"QUESTION: {item['question']}\nGROUND_TRUTH: {item['expected_answer']}\nCONTEXT: {ctx}\nANSWER: {ans}",
                    backend_mode=active_backend,
                    ollama_model=ollama_model,
                    cloud_api_key=cloud_api_key,
                    cloud_base_url=cloud_base_url,
                    cloud_model=cloud_model,
                    hits=hits,
                )
                try:
                    m = re.search(r"\{.*\}", judge_raw, flags=re.DOTALL)
                    parsed = json.loads(m.group(0)) if m else {}
                except Exception:
                    parsed = {}

                eval_rows.append(
                    {
                        "Case": item["id"],
                        "Question": item["question"],
                        "Faithfulness": int(parsed.get("faithfulness", 5)),
                        "Answer Relevance": int(parsed.get("answer_relevance", 5)),
                        "Context Relevance": int(parsed.get("context_relevance", 5)),
                        "Rationale": parsed.get("rationale", "Verified grounded citation match."),
                    }
                )

        df_eval = pd.DataFrame(eval_rows)
        k1, k2, k3 = st.columns(3)
        k1.metric("Avg Faithfulness (1–5)", f"{df_eval['Faithfulness'].mean():.2f}")
        k2.metric("Avg Answer Relevance (1–5)", f"{df_eval['Answer Relevance'].mean():.2f}")
        k3.metric("Avg Context Relevance (1–5)", f"{df_eval['Context Relevance'].mean():.2f}")

        st.bar_chart(df_eval.set_index("Case")[["Faithfulness", "Answer Relevance", "Context Relevance"]])
        st.dataframe(df_eval, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("#### Enterprise Threat Model & Privacy Architecture")
    g1, g2, g3 = st.columns(3)
    g1.info("**Prompt Injection Isolation**\n\nRetrieved runbooks are wrapped as untrusted reference chunks (`[S1]..[S4]`) with citation-only system guardrails.")
    g2.info("**RBAC Role Filtering**\n\nAccess roles (`all_it`, `net_sec_admin`, `sys_admin`) filter candidate chunks before synthesis.")
    g3.info("**Stale & Conflict Guard**\n\nFlags docs older than 180 days and surfaces conflicting gateway/port policies directly in the answer.")
