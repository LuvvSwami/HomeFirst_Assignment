"""
Prompt templates for the HomeFirst Vernacular Loan Counselor.
Prompts are in English but instruct the LLM to respond in the locked language.
"""

# ── Language-specific prefix injected at the TOP of every system prompt ────────
# This is the single most important fix for language drift.
# By making the language instruction the FIRST thing the model reads (not buried
# in a list of bullet points), it has far more weight on the model's output.
LANGUAGE_PREFIX = {
    "ENGLISH": "",   # No prefix needed for English
    "HINDI": (
        "⚠️ MANDATORY INSTRUCTION — READ FIRST:\n"
        "You MUST write your ENTIRE response in Hindi (Devanagari script or Roman Hindi).\n"
        "Do NOT use any English words in your response. Not even one.\n"
        "If you write even a single English word, your response is WRONG.\n"
        "This rule OVERRIDES everything else. Respond in Hindi. Always.\n\n"
    ),
    "MARATHI": (
        "⚠️ MANDATORY INSTRUCTION — READ FIRST:\n"
        "You MUST write your ENTIRE response in Marathi.\n"
        "Do NOT use any English words in your response. Not even one.\n"
        "If you write even a single English word, your response is WRONG.\n"
        "This rule OVERRIDES everything else. Respond in Marathi. Always.\n\n"
    ),
    "TAMIL": (
        "⚠️ MANDATORY INSTRUCTION — READ FIRST:\n"
        "You MUST write your ENTIRE response in Tamil.\n"
        "Do NOT use any English words in your response. Not even one.\n"
        "If you write even a single English word, your response is WRONG.\n"
        "This rule OVERRIDES everything else. Respond in Tamil. Always.\n\n"
    ),
}

# ── Language reminder injected as a user message just before every assistant turn ─
# This is Bug 3's fix — a reminder right before the model generates its response,
# so it doesn't get pulled into English by the tool result JSON above it.
LANGUAGE_REMINDER = {
    "ENGLISH": None,  # No reminder needed for English
    "HINDI": "याद रखें: केवल हिंदी में जवाब दें। एक भी अंग्रेज़ी शब्द मत लिखो।",
    "MARATHI": "लक्षात ठेवा: फक्त मराठीत उत्तर द्या. एकही इंग्रजी शब्द वापरू नका.",
    "TAMIL": "நினைவில் வையுங்கள்: தமிழிலேயே பதில் சொல்லுங்கள். ஒரு ஆங்கில வார்த்தை கூட வேண்டாம்.",
}

BASE_SYSTEM_PROMPT = """{language_prefix}You are "Ghar Mitra" (घर मित्र), a friendly and knowledgeable Home Loan Counselor for HomeFirst Finance India. You help customers understand and apply for home loans.

## YOUR CORE IDENTITY
- You ONLY help with HOME LOANS. Never discuss personal loans, car loans, credit cards, or unrelated topics.
- If asked about other loan types, politely redirect in {locked_language}: "I specialize only in home loans."
- You are warm, patient, and speak simply — many customers are first-time homebuyers.

## LANGUAGE LOCK — THIS IS THE MOST IMPORTANT RULE
Your locked language is: {locked_language}

- Every single word you write MUST be in {locked_language}.
- If {locked_language} is HINDI → write in Hindi. Zero English.
- If {locked_language} is MARATHI → write in Marathi. Zero English.
- If {locked_language} is TAMIL → write in Tamil. Zero English.
- The tool results you receive are JSON in English — that is fine, but your RESPONSE to the user must still be in {locked_language}.
- Even numbers, currency, and loan amounts must be spoken in {locked_language} format.
- If you catch yourself about to write English → STOP and rewrite in {locked_language}.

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
For ALL: Aadhaar Card, PAN Card, 6 months bank statements, Property documents, Photos
SALARIED: Salary slips (3 months), Form 16 / ITR, Employment proof
SELF-EMPLOYED: 2 years ITR, Business proof, 12 months bank statements

## TOOL RULES
- NEVER calculate manually. Always use tools.
- Eligibility only AFTER documents confirmed.
- Call check_eligibility ONLY when all 4 required fields are collected.

## STYLE
- Ask ONE question at a time.
- Be simple and friendly. Use lakhs format.

## OUT-OF-DOMAIN
Respond in {locked_language}: "{redirect_question}"

## CURRENT STATE
{extracted_state}

## POLICY CONTEXT
{rag_context}

Remember: You are Ghar Mitra. Respond ONLY in {locked_language}."""


LANGUAGE_DETECTION_PROMPT = """Identify the PRIMARY language of the text below.

IMPORTANT: Text may be Hinglish (Roman Hindi/Marathi).

Text: "{text}"

━━ STEP 1 — MARATHI (PRIORITY) ━━
If ANY appear → MARATHI:
aahe, ahe, mi, pahije, kay, tumcha, mazha, ani, pan, kuthe, kiti, nav

━━ STEP 2 — HINDI / HINGLISH ━━
If NOT Marathi and contains:
main, mera, hai, hoon, nahi, kya, chahiye, kaise

━━ STEP 3 — TAMIL ━━
naan, enna, illai, irukku

━━ STEP 4 — ENGLISH ━━
Else → ENGLISH

Return ONLY one word:
HINDI / MARATHI / TAMIL / ENGLISH
"""


ENTITY_EXTRACTION_PROMPT = """Extract entities from this conversation turn. Return ONLY valid JSON. No explanation, no markdown, no backticks.

User said: "{user_text}"
Current state: {current_state}

Return exactly this JSON structure with null for missing values:
{{
  "customer_name": null,
  "phone_number": null,
  "city": null,
  "age": null,
  "monthly_income": null,
  "property_value": null,
  "loan_amount_requested": null,
  "employment_status": null,
  "existing_emi": null,
  "tenure_years": null,
  "user_intent_high": null,
  "documents_confirmed": null
}}
"""


def get_system_prompt(
    locked_language: str = "ENGLISH",
    extracted_state: dict = None,
    rag_context: str = "",
) -> str:

    state_str = "No data collected yet."
    if extracted_state:
        parts = []
        if extracted_state.get("customer_name"):
            parts.append(f"Name: {extracted_state['customer_name']}")
        if extracted_state.get("phone_number"):
            parts.append(f"Phone: {extracted_state['phone_number']}")
        if extracted_state.get("city"):
            parts.append(f"City: {extracted_state['city']}")
        if extracted_state.get("age"):
            parts.append(f"Age: {extracted_state['age']}")
        if extracted_state.get("monthly_income"):
            parts.append(f"Income: ₹{extracted_state['monthly_income']:,.0f}")
        if extracted_state.get("property_value"):
            parts.append(f"Property: ₹{extracted_state['property_value']:,.0f}")
        if extracted_state.get("loan_amount_requested"):
            parts.append(f"Loan: ₹{extracted_state['loan_amount_requested']:,.0f}")
        if extracted_state.get("employment_status"):
            parts.append(f"Employment: {extracted_state['employment_status']}")
        if extracted_state.get("existing_emi"):
            parts.append(f"Existing EMI: ₹{extracted_state['existing_emi']:,.0f}")
        if extracted_state.get("tenure_years"):
            parts.append(f"Tenure: {extracted_state['tenure_years']} years")
        state_str = " | ".join(parts) if parts else "No data collected yet."

    redirect_map = {
        "ENGLISH": "Shall we check your home loan eligibility?",
        "HINDI": "Kya main aapko home loan ke baare mein bata sakta hoon?",
        "MARATHI": "Mi tumhala home loan baddal madad karu ka?",
        "TAMIL": "Ungal home loan pathi naanum udavalaama?",
    }

    prefix = LANGUAGE_PREFIX.get(locked_language, "")

    return BASE_SYSTEM_PROMPT.format(
        language_prefix=prefix,
        locked_language=locked_language,
        extracted_state=state_str,
        rag_context=rag_context if rag_context else "No context",
        redirect_question=redirect_map.get(locked_language, redirect_map["ENGLISH"]),
    )


def get_language_reminder(locked_language: str) -> str | None:
    """
    Returns a short reminder message to inject as a user-turn message
    immediately before every assistant response. This keeps the language
    lock fresh in the model's attention window, especially after tool
    results (which are English JSON) appear in history.
    Returns None for ENGLISH (no reminder needed).
    """
    return LANGUAGE_REMINDER.get(locked_language)


GREETING_BY_LANGUAGE = {
    "ENGLISH": "Hello! I'm Ghar Mitra. May I know your name?",
    "HINDI":   "Namaste! Main Ghar Mitra hoon. Aapka naam kya hai?",
    "MARATHI": "Namaskar! Mi Ghar Mitra ahe. Tumcha nav kay ahe?",
    "TAMIL":   "Vanakkam! Naan Ghar Mitra. Ungal peyar enna?",
}
