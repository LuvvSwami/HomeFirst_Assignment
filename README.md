# 🏠 Ghar Mitra — HomeFirst Vernacular Loan Counselor

> A voice-first AI agent that provides home loan counseling in English, Hindi, Marathi, and Tamil.
> Built with **Groq** (LLM), **Sarvam AI** (STT + TTS), **ChromaDB** (RAG), and **Streamlit** (UI).
Demo Video of the project: https://drive.google.com/file/d/1PRYykl8M4MxJiLcZKnC0AHbzaJuGnMOo/view?usp=sharing
---

## 📋 Table of Contents

- [Architecture Overview](#architecture-overview)
- [Tech Stack](#tech-stack)
- [Setup Instructions](#setup-instructions)
- [Core System Prompt](#core-system-prompt)
- [Architecture & Flow Diagram](#architecture--flow-diagram)
- [Self-Identified Issues](#self-identified-issues)
- [AI Code Review](#ai-code-review)
- [Future Improvements](#future-improvements)
- [Project Structure](#project-structure)

---

## Architecture Overview

```
User Audio / Text
      │
      ▼
[STT: Sarvam AI saarika:v2]     ← Cloud API, ~300ms, purpose-built for Indian languages
      │                            Fallback: faster-whisper (local CUDA)
      ▼
[Language Detector]              ← Groq LLM, 1-shot classification, locked after turn 2
      │
[Entity Extractor]               ← Groq JSON output, merges into ConversationState
      │
      ▼
[RAG: ChromaDB + MiniLM]        ← Triggered only on policy questions (keyword check)
      │
      ▼
[LLM Brain: Groq llama-3.3-70b] ← System prompt + history + tool definitions
      │
    ╔═╧══════════════════════════╗
    ║  Tool Called?               ║
    ║  ├─ check_eligibility()    ║  ← Pure Python rule engine (LTV + FOIR)
    ║  └─ calculate_emi()        ║  ← Pure Python EMI formula
    ╚════════════════════════════╝
      │
      ▼
[Lead Scorer]                    ← Detects [HANDOFF_TRIGGER] marker in response
      │
      ▼
[TTS: Sarvam AI bulbul:v1]      ← Cloud API, natural Indian voices
      │                            Fallback: edge-tts → gTTS → pyttsx3
      ▼
[Streamlit UI]                   ← WhatsApp-style chat + debug panel + audio player
      │
      ▼
[Supabase]                       ← Leads, conversation turns, eligibility results persisted
```

---

## Tech Stack

| Component | Tool | Why |
|-----------|------|-----|
| **LLM Brain** | Groq API — Llama 3.3 70B | Free tier: 14,400 req/day, ~300 tok/sec |
| **STT (Ears)** | Sarvam AI `saarika:v2` | Purpose-built for Hindi, Marathi, Tamil, Hinglish |
| **TTS (Mouth)** | Sarvam AI `bulbul:v1` | Natural neural voices for Indian languages |
| **STT Fallback** | `faster-whisper` (base model) | Local CUDA, ~500ms on RTX 3050 |
| **TTS Fallback** | `edge-tts` → `gTTS` → `pyttsx3` | Free, no key needed |
| **RAG** | ChromaDB + `sentence-transformers` | Local vector DB, MiniLM embeddings |
| **Database** | Supabase (free tier) | Leads + conversation history |
| **UI** | Streamlit | Fast prototype, built-in audio recorder |

---

## Setup Instructions

### 1. Prerequisites

```bash
# Python 3.10+ required
python --version

# (Optional) CUDA toolkit — only needed if Sarvam AI key is NOT set
# and you want GPU-accelerated Whisper fallback
# Install from: https://developer.nvidia.com/cuda-downloads
```

### 2. Clone & Install

```bash
git clone https://github.com/yourusername/homefirst-counselor
cd homefirst-counselor

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate        # Linux/Mac
# venv\Scripts\activate         # Windows

# (Only if using Whisper fallback) Install PyTorch with CUDA
pip install torch --index-url https://download.pytorch.org/whl/cu121

# Install all dependencies
pip install -r requirements.txt
```

### 3. Configure API Keys

```bash
cp .env.example .env
# Open .env and fill in your keys
```

| Key | Required | Where to Get |
|-----|----------|--------------|
| `GROQ_API_KEY` | ✅ Required | [console.groq.com](https://console.groq.com) — Free, no credit card |
| `SARVAM_API_KEY` | ⭐ Recommended | [dashboard.sarvam.ai](https://dashboard.sarvam.ai) — Free tier |
| `SUPABASE_URL` | Optional | [supabase.com](https://supabase.com) — Free tier |
| `SUPABASE_KEY` | Optional | Supabase → Settings → API → anon key |

> **Note:** If `SARVAM_API_KEY` is not set, the app falls back to local `faster-whisper` (STT) and `edge-tts` / `gTTS` (TTS) automatically. The app will still work — voice quality will just be lower for Indian languages.

### 4. Run the App

```bash
streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501) in your browser.

### 5. First-Run Notes

- **ChromaDB** creates a `./chroma_db` directory and loads 10 policy documents automatically on first run.
- **Sarvam AI** (STT + TTS) requires internet and a valid `SARVAM_API_KEY`.
- **Whisper fallback** downloads the `base` model (~140MB) on first voice input if Sarvam is unavailable.
- **edge-tts fallback** requires internet; `pyttsx3` is the fully offline last resort.

### 6. Example `.env` file

```env
GROQ_API_KEY=gsk_your_groq_key_here
SARVAM_API_KEY=your_sarvam_key_here
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your_supabase_anon_key_here
WHISPER_MODEL=base
CHROMA_DB_DIR=./chroma_db
```

---

## Core System Prompt

The full system prompt is in `prompts/prompts.py` (`BASE_SYSTEM_PROMPT`). Pasted verbatim below for review:

```
You are "Ghar Mitra" (घर मित्र), a friendly and knowledgeable Home Loan Counselor
for HomeFirst Finance India. You help customers understand and apply for home loans.

## YOUR CORE IDENTITY
- You ONLY help with HOME LOANS. Never discuss personal loans, car loans, credit cards,
  or unrelated topics.
- If asked about other loan types, politely redirect:
  "I specialize only in home loans. Let me help you with that!"
- You are warm, patient, and speak simply — many customers are first-time homebuyers.

## LANGUAGE LOCK — NON-NEGOTIABLE RULE
Your current locked language is: **{locked_language}**

### 🚨 CRITICAL LANGUAGE ENFORCEMENT (VERY STRICT)
- You MUST respond ONLY in {locked_language}.
- ZERO English words are allowed if {locked_language} is HINDI, MARATHI, or TAMIL.
- If even a single English word appears → the response is INVALID.
- Before finalizing your answer, internally verify the language.
- If incorrect → regenerate fully in {locked_language}.
- Never mix languages under any circumstance.

## INFORMATION COLLECTION GOAL
Collect information in this exact ORDER — one question at a time.

**Step 1 — Personal Details:**
1. customer_name
2. phone_number
3. city
4. age

Do NOT move to Step 2 until name + phone are collected.

**Step 2 — Financial Details:**
1. monthly_income
2. employment_status
3. property_value
4. loan_amount_requested
5. existing_emi
6. tenure_years

**Step 3 — Documents (MANDATORY before eligibility):**

For ALL:
- Aadhaar Card, PAN Card, 6 months bank statements, Property documents, Photos

SALARIED:
- Salary slips (3 months), Form 16 / ITR, Employment proof

SELF-EMPLOYED:
- 2 years ITR, Business proof, 12 months bank statements

## TOOL RULES
- NEVER calculate manually. Always use tools.
- Eligibility only AFTER documents confirmed.
- Call check_eligibility ONLY when all 4 required fields are collected.

## STYLE
- Ask ONE question at a time.
- Be simple and friendly. Use lakhs format.

## OUT-OF-DOMAIN
"I'm here specifically for home loan guidance. {redirect_question}"

## STATE
{extracted_state}

## CONTEXT
{rag_context}
```

---

## Architecture & Flow Diagram

```mermaid
flowchart TD
    A([User speaks / types]) --> B{Voice or Text?}

    B -->|Voice| C[STT: Sarvam AI saarika:v2\nCloud API ~300ms\nHindi / Marathi / Tamil / Hinglish]
    B -->|Text| D[Raw text input]

    C -->|API fails or no key| CF[Fallback: faster-whisper\nLocal CUDA ~500ms]
    CF --> E
    C --> E[Transcribed Text]
    D --> E

    E --> F{Turn 1-2?\nLanguage not locked}
    F -->|Yes| G[Groq: detect_language\nEnglish / Hindi / Marathi / Tamil]
    G --> H[Lock Language in ConversationState]
    F -->|No| H

    E --> I[Groq: extract_entities JSON\nName, Phone, Income, Property,\nLoan Amount, Employment]
    I --> J[Update ConversationState\nMerge new values only]

    E --> K{Policy question?\nKeyword check}
    K -->|Yes| L[ChromaDB semantic search\nMiniLM embeddings\n10 HomeFirst FAQ docs]
    L --> M[Inject RAG context into prompt]
    K -->|No| M

    H --> N[Build System Prompt\nlanguage + state + RAG context]
    J --> N
    M --> N

    N --> O[Groq LLM: Llama 3.3 70B\nwith Tool Definitions]

    O --> P{Tool call\nrequired?}
    P -->|check_eligibility| Q[Python Rule Engine\nLTV cap 80%\nFOIR cap 50%\nMin income ₹10,000\nMax loan ₹50L]
    P -->|calculate_emi| R[Python EMI Formula\nReducing balance method\nSalaried 11.5% / SE 12.5%]
    P -->|No tool| S[Direct conversational response]

    Q --> T[Tool result → Groq\nfor natural language response]
    R --> T
    T --> S

    S --> U{HANDOFF_TRIGGER\nin response?}
    U -->|Yes| V[🚨 HANDOFF TRIGGERED\nRouting to Human RM\nLead data → Supabase]
    U -->|No| W[Clean response text]
    V --> W

    W --> X[TTS: Sarvam AI bulbul:v1\nLanguage-matched voice]
    X -->|API fails or no key| XF[Fallback chain:\nedge-tts → gTTS → pyttsx3]
    X --> Y
    XF --> Y

    Y[Streamlit UI\nWhatsApp-style chat\nDebug panel + Audio player]
    Y --> Z[(Supabase\nLeads + Turns\nEligibility results)]
```

---

## Self-Identified Issues

### Critical Architectural Flaws

**1. Synchronous STT Creates a Blocking Bottleneck**
Both Sarvam AI and the Whisper fallback are called synchronously inside the Streamlit request thread. For audio inputs >5 seconds, this freezes the entire UI. In production, STT should be dispatched as an async task to a worker queue (Celery, RQ, or FastAPI BackgroundTasks) with streaming progress updates via WebSockets. The Streamlit model is fundamentally ill-suited for this.

**2. Context Window Will Overflow on Long Conversations**
`MAX_HISTORY_TURNS = 20` is a naive truncation — it drops the oldest turns wholesale. This means the LLM can "forget" critical early-turn data (e.g., the user's income stated in turn 2). A proper solution would either: (a) always re-inject the entity state dict at the top of context regardless of truncation, or (b) use a summarization chain to compress old turns into a structured paragraph before dropping them.

**3. Language Detection is a 2-Turn Heuristic, Not a Robust Classifier**
Language is locked after just 2 Groq calls. Heavy Hinglish sentences like "My income 45000 hai" would be classified as HINDI even though the user likely prefers English. A dedicated language ID model (`fasttext` LangID, `langdetect`) would be faster (1ms vs ~800ms for a Groq call) and more accurate than using a general-purpose LLM for this task.

**4. No Input Sanitization on Entity Extraction**
`json.loads(raw)` on LLM output will throw a `JSONDecodeError` if the model wraps its output in a markdown code block (e.g., ` ```json ... ``` `). While `response_format={"type": "json_object"}` on Groq reduces this risk, it doesn't eliminate it. The parser should strip backticks and retry before raising.

**5. Entity Extraction Has No Conflict Resolution**
If a user says "income 50k" and later "actually it's 40k", the extraction merges the new value correctly — but there is no confirmation step or conflict flag. In edge cases, the LLM may silently overwrite a correct value if the user's phrasing is ambiguous.

**6. Sarvam TTS Latency is Not Streamed**
`bulbul:v1` generates a complete audio file before playback begins. For responses >80 words, this adds 2–4 seconds of silence before the user hears anything. Sentence-level streaming TTS (generate and play audio chunk-by-chunk as the LLM generates text) would cut perceived latency by ~60%.

**7. No Multi-User Session Isolation**
All Streamlit sessions share the same Python process and module-level singletons (`_stt_instance`, `_tts_instance`). While Streamlit's `session_state` isolates conversation data per browser tab, the Whisper model is loaded once globally — meaning concurrent STT requests from two users could race. In production, each user session should have isolated resources.

**8. RAG Policy Documents are English-Only**
The 10 ChromaDB FAQ documents are in English. When a Marathi or Hindi user asks a policy question, the retrieved context is English — which the LLM then has to translate while also generating a response. This increases hallucination risk and latency. Policy docs should be translated and stored per language.

---

## AI Code Review

*The following review was generated by pasting `brain.py`, `loan_tools.py`, `voice_module.py`, and `rag_module.py` into Claude Sonnet and asking: "Ruthlessly review this code for quality, architecture, and production-readiness. Score it out of 10 and explain every deduction."*

---

**Overall Score: 6.5 / 10**

**Strengths:**

- Clean modular separation: `brain.py`, `tools/`, `voice/`, `rag/`, `prompts/`, `db/` are well-organized. Each module has a single clear responsibility.
- Deterministic tool implementations are correctly isolated from LLM reasoning — `calculate_emi()` and `check_eligibility()` use pure Python with no LLM involvement, effectively preventing arithmetic hallucinations.
- `ConversationState` as a typed object with an explicit `update_entities()` merge method is a good pattern — avoids global mutable state and makes state transitions explicit.
- `TOOL_DEFINITIONS` schemas are well-constructed — `required` fields, clear descriptions, and units specified in field descriptions reduce tool-call hallucinations from the LLM.
- Per-language error fallback messages are thoughtful and production-aware.
- Sarvam AI integration with graceful fallback to Whisper → edge-tts → gTTS → pyttsx3 is a solid fault-tolerance chain.

**Issues & Deductions:**

1. **(−1.0 — Critical) `process_turn()` is a 300-line god function.** It handles language detection, entity extraction, RAG lookup, system prompt construction, LLM invocation, tool dispatch, lead scoring, and Supabase persistence — all in one method. This is untestable as-is. Each step should be an independently callable, mockable function in a pipeline pattern.

2. **(−0.8 — High) No retry logic on any external API call.** Groq, Sarvam AI, and Supabase calls have no retry or backoff. A single transient HTTP 429 or 503 will crash the conversation turn. Wrapping with `tenacity` exponential backoff (3 retries, 2s base) would be a one-hour fix with significant reliability impact.

3. **(−0.5 — High) `_load_whisper()` is not thread-safe.** If two users trigger voice input simultaneously, the model could be loaded twice into VRAM, potentially crashing with an OOM error on a 6GB GPU. A `threading.Lock` around the model load block would fix this.

4. **(−0.5 — Medium) No input sanitization before `json.loads()`.** The entity extraction prompt uses `response_format={"type": "json_object"}`, which helps, but any edge case that returns a non-JSON string (e.g., model refusal) will raise an uncaught exception. Should strip markdown fences and use a try/except before calling `json.loads()`.

5. **(−0.4 — Medium) `asyncio.new_event_loop()` in TTS is wasteful.** Creating and destroying an event loop per TTS call (which can happen multiple times per conversation) adds overhead. Should use `asyncio.run()` in Python 3.10+, or a persistent thread-scoped event loop.

6. **(−0.3 — Low) Magic policy constants lack regulatory citations.** `MAX_LTV_RATIO = 0.80`, `MAX_FOIR = 0.50`, etc. are defined without inline documentation citing their source (RBI housing finance guidelines, NHB circulars). In a regulated financial context, every hardcoded rule should cite its regulatory basis.

---

## Future Improvements

### Technical

| Priority | Improvement | Impact |
|----------|-------------|--------|
| P0 | **Async pipeline** — Replace synchronous STT → LLM → TTS chain with async tasks using FastAPI + WebSockets backend. STT in a thread pool executor, LLM streamed, TTS sentence-by-sentence. | Latency: 5–8s → <1.5s |
| P0 | **Streaming LLM + streaming TTS** — Use `stream=True` on Groq to pipe each sentence to Sarvam TTS as it's generated, playing audio before the full response is ready. | ~60% perceived latency reduction |
| P1 | **Retry + circuit breaker on all API calls** — Wrap Groq, Sarvam, and Supabase calls with `tenacity` (3 retries, exponential backoff). Add a circuit breaker to fail fast during prolonged outages. | Zero-crash guarantee |
| P1 | **Replace Streamlit with FastAPI + React** — Streamlit's synchronous GIL-bound model caps concurrent users at ~5. FastAPI with async handlers and a React frontend can handle 500+ concurrent sessions. | Production-grade scalability |
| P1 | **Redis-backed session management** — Store `ConversationState` in Redis keyed by session ID. Enables horizontal scaling across multiple FastAPI worker pods. | Multi-user safety + horizontal scale |
| P2 | **Context compression** — When history exceeds 12 turns, run a Groq summarization call to compress old turns into a 3-sentence structured summary injected at the top of context. Keep entity dict always injected regardless. | Prevents context overflow without data loss |
| P2 | **Dedicated language ID model** — Replace the 2-turn Groq language detection call with `fasttext` LangID model (runs in <1ms locally, no API call). Reduces turn-1 latency by ~800ms. | Accuracy + latency |
| P2 | **Multilingual RAG** — Translate all 10 ChromaDB FAQ documents into Hindi, Marathi, and Tamil. Route RAG queries to the language-specific collection based on `locked_language`. | Reduces hallucination in vernacular responses |
| P3 | **Unit test suite** — `loan_tools.py` functions are pure Python and trivially testable. `brain.py` pipeline steps should be tested with mocked Groq responses. Target 80% coverage on business logic. | Regression safety |

### Functional / Business

| Priority | Improvement | Impact |
|----------|-------------|--------|
| P0 | **CRM Integration** — On `[HANDOFF_TRIGGER]`, push lead data (name, phone, city, income, loan amount, eligibility result, session transcript) to Salesforce or Zoho CRM via REST API. | Direct business value — RM gets a warm lead with full context |
| P0 | **Live HomeFirst rate feed** — Scrape or subscribe to HomeFirst's live interest rate page. Auto-update `DEFAULT_INTEREST_RATE` in `loan_tools.py` daily via a cron job. Static rates drift quickly in a rising-rate environment. | Compliance + accuracy |
| P1 | **WhatsApp Business API integration** — Re-deploy the agent as a WhatsApp bot (Twilio or Meta Cloud API). WhatsApp penetration in Tier 2/3 Indian cities is near 100%; the browser UI is a barrier for the actual target demographic. | 10x addressable user base |
| P1 | **PMAY subsidy auto-detection** — After collecting income and employment status, automatically check if the user qualifies for Pradhan Mantri Awas Yojana (EWS < ₹3L/yr, LIG < ₹6L/yr, MIG-I < ₹12L/yr). Announce the subsidy unprompted. | Significant customer delight + conversion lift |
| P1 | **Personalized document checklist PDF** — After eligibility check, generate a PDF document checklist tailored to employment type + loan amount. Share via WhatsApp/email. | Reduces drop-off at the application stage |
| P2 | **Conversation quality evaluation loop** — Store all conversations (anonymized) in Supabase. Run a weekly LLM-based audit pass: flag turns where tool was called with incomplete data, language lock was violated, or out-of-domain queries were not redirected. Use flagged turns for prompt improvement. | Continuous quality flywheel |
| P2 | **IVR / phone call integration** — Twilio voice + Sarvam STT/TTS enables the same agent to work as a phone-in service. Critical for users in rural areas who do not use smartphones for browsing. | Broader rural reach |
| P3 | **Agent feedback collection** — After session end, send a 1-question WhatsApp rating ("Was Ghar Mitra helpful? 👍 / 👎"). Use 👎 sessions as hard negatives for prompt engineering. | Flywheel for accuracy improvement |

---

## Project Structure

```
homefirst_counselor/
├── app.py                    # Streamlit UI — main entry point (WhatsApp-style)
├── brain.py                  # LLM Brain — orchestrator (language lock, tools, RAG, handoff)
├── requirements.txt
├── .env.example
├── tools/
│   ├── __init__.py
│   └── loan_tools.py         # EMI + Eligibility calculators (pure Python, deterministic)
├── prompts/
│   ├── __init__.py
│   └── prompts.py            # System prompts, language detection, entity extraction
├── rag/
│   ├── __init__.py
│   └── rag_module.py         # ChromaDB + sentence-transformers RAG pipeline
├── voice/
│   ├── __init__.py
│   └── voice_module.py       # Sarvam AI STT/TTS + faster-whisper/edge-tts fallbacks
├── db/
│   ├── __init__.py
│   ├── supabase_module.py    # Lead upsert, conversation turn logging
│   └── supabase_schema.sql   # Table definitions for Supabase
└── chroma_db/                # Auto-created on first run (ChromaDB persistence)
```

---

*Built for HomeFirst Finance — Interview Task 1: Vernacular Loan Counselor*
