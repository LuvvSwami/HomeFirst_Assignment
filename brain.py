"""
HomeFirst Loan Counselor — LLM Brain
Orchestrates: Language Lock, Entity Extraction, Tool Calling, RAG, Lead Scoring.

LLM Provider: Groq (free tier — llama-3.3-70b, ~300 tokens/sec, very fast)
"""

import json
import logging
import os
import re
import time
from typing import Any, Optional

from groq import Groq

# Internal imports
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from tools.loan_tools import calculate_emi, check_eligibility, TOOL_DEFINITIONS
from prompts.prompts import (
    ENTITY_EXTRACTION_PROMPT,
    GREETING_BY_LANGUAGE,
    LANGUAGE_DETECTION_PROMPT,
    get_system_prompt,
    get_language_reminder,
)
from rag.rag_module import HomeFirstRAG
from db.supabase_module import upsert_lead, save_turn, save_eligibility_result
from db.supabase_module import generate_session_id

logger = logging.getLogger(__name__)

GROQ_MODEL = "llama-3.3-70b-versatile"
MAX_HISTORY_TURNS = 20   # Prevent context overflow


class ConversationState:
    """Holds all mutable state for a single conversation session."""

    def __init__(self):
        self.session_id: str = generate_session_id()
        self.locked_language: str = "ENGLISH"
        self.language_locked: bool = False
        self.turn_count: int = 0
        self.handoff_triggered: bool = False

        # Extracted personal info (collected first)
        self.entities: dict = {
            "customer_name": None,
            "phone_number": None,
            "city": None,
            "age": None,
            "monthly_income": None,
            "property_value": None,
            "loan_amount_requested": None,
            "employment_status": None,
            "existing_emi": 0,
            "tenure_years": 15,
            "user_intent_high": False,
            "documents_confirmed": False,
        }

        # Tool call results
        self.last_eligibility_result: Optional[dict] = None
        self.last_emi_result: Optional[dict] = None
        self.tool_called_this_turn: bool = False

        # Message history (sent to LLM)
        self.history: list[dict] = []

    def update_entities(self, new_entities: dict):
        """Merge new extracted entities, preserving existing values."""
        for key, value in new_entities.items():
            if value is not None and value != "" and value != 0:
                self.entities[key] = value
            elif key == "existing_emi" and value == 0:
                self.entities[key] = 0

    def has_personal_info(self) -> bool:
        e = self.entities
        return all([e.get("customer_name"), e.get("phone_number")])

    def has_all_required(self) -> bool:
        e = self.entities
        return self.has_personal_info() and all([
            e.get("monthly_income"),
            e.get("property_value"),
            e.get("loan_amount_requested"),
            e.get("employment_status"),
        ])

    def to_debug_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "language": self.locked_language,
            "language_locked": self.language_locked,
            "turn_count": self.turn_count,
            "entities": self.entities,
            "tool_called": self.tool_called_this_turn,
            "handoff_triggered": self.handoff_triggered,
            "eligibility": self.last_eligibility_result,
            "emi": self.last_emi_result,
        }


class LoanCounselorBrain:
    """
    Main orchestrator for the HomeFirst Vernacular Loan Counselor.
    Uses Groq (free LLM API) as the reasoning engine.
    """

    def __init__(self):
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY not set. Get a free key at https://console.groq.com")

        self.client = Groq(api_key=api_key)
        self.rag = HomeFirstRAG()
        logger.info("LoanCounselorBrain initialized.")

    # ─── Language Detection ────────────────────────────────────────────────────

    def detect_language(self, text: str) -> str:
        """Use LLM to detect primary language of text."""
        try:
            resp = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": LANGUAGE_DETECTION_PROMPT.format(text=text),
                    }
                ],
                max_tokens=10,
                temperature=0,
            )
            lang = resp.choices[0].message.content.strip().upper()
            if lang not in ("ENGLISH", "HINDI", "MARATHI", "TAMIL"):
                lang = "ENGLISH"
            return lang
        except Exception as e:
            logger.warning(f"Language detection failed: {e}")
            return "ENGLISH"

    # ─── Entity Extraction ─────────────────────────────────────────────────────

    def extract_entities(self, user_text: str, current_state: dict) -> dict:
        """Extract financial entities from user text via LLM."""
        try:
            prompt = ENTITY_EXTRACTION_PROMPT.format(
                user_text=user_text,
                current_state=json.dumps(current_state, ensure_ascii=False),
            )
            resp = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0,
                response_format={"type": "json_object"},
            )
            raw = resp.choices[0].message.content.strip()
            extracted = json.loads(raw)
            logger.info(f"Extracted entities: {extracted}")
            return extracted
        except Exception as e:
            logger.warning(f"Entity extraction failed: {e}")
            return {}

    # ─── Tool Execution ────────────────────────────────────────────────────────

    def _execute_tool(self, tool_name: str, tool_args: dict) -> dict:
        """Execute the appropriate Python tool and return result."""
        if tool_name == "calculate_emi":
            return calculate_emi(**tool_args)
        elif tool_name == "check_eligibility":
            return check_eligibility(**tool_args)
        else:
            return {"error": f"Unknown tool: {tool_name}"}

    # ─── Main Chat Turn ────────────────────────────────────────────────────────

    def process_turn(self, user_text: str, state: ConversationState) -> dict:
        """
        Process one conversation turn.

        Returns:
            {
                "response_text": str,
                "handoff": bool,
                "state_snapshot": dict,
                "latency_ms": float,
            }
        """
        t0 = time.time()
        state.turn_count += 1
        state.tool_called_this_turn = False

        # 1. Language detection (first 2 turns only, then locked)
        if not state.language_locked:
            if state.turn_count <= 2:
                detected = self.detect_language(user_text)
                state.locked_language = detected
                if state.turn_count >= 2:
                    state.language_locked = True
                    logger.info(f"Language LOCKED: {state.locked_language}")

                    # FIX Bug 4: If language locked to non-English, the first
                    # bot message in history was the English greeting. That
                    # English assistant message permanently biases the model.
                    # Replace it with the same greeting in the locked language
                    # so history is fully in the locked language from the start.
                    if state.locked_language != "ENGLISH" and state.history:
                        locked_greeting = GREETING_BY_LANGUAGE.get(
                            state.locked_language, GREETING_BY_LANGUAGE["ENGLISH"]
                        )
                        for i, msg in enumerate(state.history):
                            if msg["role"] == "assistant":
                                state.history[i] = {
                                    "role": "assistant",
                                    "content": locked_greeting,
                                }
                                break
            else:
                state.language_locked = True

        # 2. Extract entities
        new_entities = self.extract_entities(user_text, state.entities)
        state.update_entities(new_entities)

        # 3. RAG context if policy question
        rag_context = ""
        if self.rag.is_policy_question(user_text):
            rag_context = self.rag.query(user_text)
            logger.info(f"RAG retrieved: {rag_context[:80]}...")

        # 4. Build system prompt with current state
        system_prompt = get_system_prompt(
            locked_language=state.locked_language,
            extracted_state=state.entities,
            rag_context=rag_context,
        )

        # 5. Trim history to prevent overflow
        if len(state.history) > MAX_HISTORY_TURNS * 2:
            state.history = state.history[-(MAX_HISTORY_TURNS * 2):]

        # 6. Append user message
        state.history.append({"role": "user", "content": user_text})

        # 7. Call LLM with tools
        # FIX: Inject a language reminder as the last user message before
        # every assistant turn. This keeps the language lock fresh in the
        # model's attention window, especially after English tool result JSON
        # appears in history and pulls the model back toward English.
        reminder = get_language_reminder(state.locked_language)
        history_with_reminder = state.history.copy()
        if reminder:
            history_with_reminder.append({"role": "user", "content": reminder})

        messages = [{"role": "system", "content": system_prompt}] + history_with_reminder

        try:
            response = self.client.chat.completions.create(
                model=GROQ_MODEL,
                messages=messages,
                tools=TOOL_DEFINITIONS,
                tool_choice="auto",
                max_tokens=512,
                temperature=0.4,
            )

            msg = response.choices[0].message
            finish_reason = response.choices[0].finish_reason

            # 8. Handle tool calls
            if finish_reason == "tool_calls" and msg.tool_calls:
                state.tool_called_this_turn = True
                tool_results_for_history = []

                # Append assistant's tool call to history
                state.history.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })

                for tool_call in msg.tool_calls:
                    fn_name = tool_call.function.name
                    try:
                        fn_args = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        fn_args = {}

                    logger.info(f"Tool called: {fn_name}({fn_args})")
                    result = self._execute_tool(fn_name, fn_args)
                    logger.info(f"Tool result: {result}")

                    # Store results in state
                    if fn_name == "check_eligibility":
                        state.last_eligibility_result = result
                    elif fn_name == "calculate_emi":
                        state.last_emi_result = result

                    tool_results_for_history.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

                # Add tool results to history and get final response
                state.history.extend(tool_results_for_history)

                # FIX: This is the most critical spot for language drift.
                # The tool result JSON above is in English. Without the reminder
                # injected right here, the model reads English JSON and responds
                # in English. We inject the reminder as the last message so it's
                # the freshest thing in the model's attention when it generates.
                history2_with_reminder = state.history.copy()
                if reminder:
                    history2_with_reminder.append({"role": "user", "content": reminder})

                messages2 = [{"role": "system", "content": system_prompt}] + history2_with_reminder
                response2 = self.client.chat.completions.create(
                    model=GROQ_MODEL,
                    messages=messages2,
                    max_tokens=600,
                    temperature=0.4,
                )
                final_msg = response2.choices[0].message
                response_text = final_msg.content or ""
            else:
                response_text = msg.content or ""

            # 9. Check for handoff trigger
            handoff = "[HANDOFF_TRIGGER]" in response_text
            if handoff:
                state.handoff_triggered = True
                logger.warning("🚨 HANDOFF TRIGGERED: Routing to Human RM")

            # Clean response (remove trigger marker before display)
            clean_response = response_text.replace("[HANDOFF_TRIGGER]", "").strip()

            # 10. Append assistant response to history
            state.history.append({"role": "assistant", "content": clean_response})

            latency_ms = (time.time() - t0) * 1000

            # 11. Persist to Supabase (non-blocking — failures are logged, not raised)
            save_turn(state.session_id, state.turn_count * 2 - 1, "user", user_text)
            save_turn(state.session_id, state.turn_count * 2,     "bot",  clean_response, round(latency_ms, 1))
            upsert_lead(state.session_id, state.entities, state.locked_language, state.handoff_triggered, state.turn_count)
            if state.last_eligibility_result:
                save_eligibility_result(state.session_id, state.last_eligibility_result)

            return {
                "response_text": clean_response,
                "handoff": handoff,
                "state_snapshot": state.to_debug_dict(),
                "latency_ms": round(latency_ms, 1),
            }

        except Exception as e:
            logger.error(f"LLM call failed: {e}", exc_info=True)
            error_msgs = {
                "ENGLISH": "I'm sorry, I had a technical issue. Could you please repeat that?",
                "HINDI": "Maafi kijiye, koi technical problem aayi. Kya aap dobara bol sakte hain?",
                "MARATHI": "Maaf kara, technical problem aaali. Punha saangayal?",
                "TAMIL": "Manikkireen, technical problem vandhadhu. Meendum solluveengala?",
            }
            fallback = error_msgs.get(state.locked_language, error_msgs["ENGLISH"])
            state.history.append({"role": "assistant", "content": fallback})
            return {
                "response_text": fallback,
                "handoff": False,
                "state_snapshot": state.to_debug_dict(),
                "latency_ms": round((time.time() - t0) * 1000, 1),
            }

    def get_greeting(self, language: str = "ENGLISH") -> str:
        return GREETING_BY_LANGUAGE.get(language, GREETING_BY_LANGUAGE["ENGLISH"])
