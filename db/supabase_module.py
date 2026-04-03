"""
Supabase Database Module — HomeFirst Loan Counselor
Persists leads, conversation turns, and eligibility results.

Tables:
  leads              — one row per customer session (personal + financial info)
  conversation_turns — every message exchanged (user + bot)
  eligibility_results — tool call results stored per session

Setup:
  1. Create a Supabase project at https://supabase.com (free tier)
  2. Run schema/supabase_schema.sql in the SQL Editor
  3. Set SUPABASE_URL and SUPABASE_KEY in your .env file
"""

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


def _get_client():
    """Lazy-load Supabase client. Returns None if not configured."""
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()

    if not url or not key:
        logger.warning("Supabase not configured — SUPABASE_URL or SUPABASE_KEY missing. Running without DB.")
        return None

    try:
        from supabase import create_client
        return create_client(url, key)
    except ImportError:
        logger.error("supabase-py not installed. Run: pip install supabase")
        return None
    except Exception as e:
        logger.error(f"Supabase client init failed: {e}")
        return None


def generate_session_id() -> str:
    """Generate a unique session ID for this conversation."""
    return str(uuid.uuid4())


# ─── Lead Upsert ──────────────────────────────────────────────────────────────

def upsert_lead(session_id: str, entities: dict, language: str, handoff_triggered: bool, turn_count: int) -> bool:
    """
    Insert or update the lead record for this session.
    Called after every turn so the record is always current.
    """
    client = _get_client()
    if not client:
        return False

    try:
        data = {
            "session_id":            session_id,
            "customer_name":         entities.get("customer_name"),
            "phone_number":          entities.get("phone_number"),
            "city":                  entities.get("city"),
            "age":                   entities.get("age"),
            "language":              language,
            "employment_status":     entities.get("employment_status"),
            "monthly_income":        entities.get("monthly_income"),
            "property_value":        entities.get("property_value"),
            "loan_amount_requested": entities.get("loan_amount_requested"),
            "existing_emi":          entities.get("existing_emi", 0),
            "tenure_years":          entities.get("tenure_years", 15),
            "documents_confirmed":   entities.get("documents_confirmed", False),
            "user_intent_high":      entities.get("user_intent_high", False),
            "handoff_triggered":     handoff_triggered,
            "turn_count":            turn_count,
            "updated_at":            datetime.now(timezone.utc).isoformat(),
        }

        client.table("leads").upsert(data, on_conflict="session_id").execute()
        logger.info(f"DB: lead upserted for session {session_id[:8]}...")
        return True

    except Exception as e:
        logger.error(f"DB upsert_lead failed: {e}")
        return False


# ─── Conversation Turn ─────────────────────────────────────────────────────────

def save_turn(session_id: str, turn_number: int, role: str, text: str, latency_ms: Optional[float] = None) -> bool:
    """
    Save a single conversation turn (user message or bot response).
    role: "user" or "bot"
    """
    client = _get_client()
    if not client:
        return False

    try:
        data = {
            "session_id":  session_id,
            "turn_number": turn_number,
            "role":        role,
            "text":        text,
            "latency_ms":  latency_ms,
            "created_at":  datetime.now(timezone.utc).isoformat(),
        }
        client.table("conversation_turns").insert(data).execute()
        logger.debug(f"DB: turn {turn_number} ({role}) saved for session {session_id[:8]}...")
        return True

    except Exception as e:
        logger.error(f"DB save_turn failed: {e}")
        return False


# ─── Eligibility Result ────────────────────────────────────────────────────────

def save_eligibility_result(session_id: str, result: dict) -> bool:
    """
    Save the eligibility check result for this session.
    Upserts so only the latest result per session is kept.
    """
    client = _get_client()
    if not client:
        return False

    try:
        emi = result.get("emi_details") or {}
        data = {
            "session_id":       session_id,
            "eligible":         result.get("eligible", False),
            "approved_amount":  result.get("approved_amount", 0),
            "rejection_code":   result.get("rejection_code"),
            "rejection_reason": result.get("reason"),
            "interest_rate":    result.get("interest_rate_applied"),
            "foir_percentage":  result.get("foir_percentage"),
            "emi_amount":       emi.get("emi"),
            "tenure_months":    emi.get("tenure_months"),
            "full_result_json": json.dumps(result, ensure_ascii=False),
            "created_at":       datetime.now(timezone.utc).isoformat(),
        }
        client.table("eligibility_results").upsert(data, on_conflict="session_id").execute()
        logger.info(f"DB: eligibility result saved for session {session_id[:8]}...")
        return True

    except Exception as e:
        logger.error(f"DB save_eligibility_result failed: {e}")
        return False


# ─── Health Check ─────────────────────────────────────────────────────────────

def check_connection() -> dict:
    """
    Test Supabase connectivity. Returns status dict for the settings panel.
    """
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_KEY", "").strip()

    if not url or not key:
        return {"connected": False, "reason": "SUPABASE_URL or SUPABASE_KEY not set"}

    client = _get_client()
    if not client:
        return {"connected": False, "reason": "supabase-py not installed"}

    try:
        # Lightweight probe — just check the table exists
        client.table("leads").select("session_id").limit(1).execute()
        return {"connected": True, "url": url}
    except Exception as e:
        return {"connected": False, "reason": str(e)}
