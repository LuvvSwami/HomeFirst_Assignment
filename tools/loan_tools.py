"""
HomeFirst Loan Tools — Deterministic Rule Engine
Based on HomeFirst Finance India parameters (LTV, FOIR, income norms)
"""

from typing import Optional
import math


# ─── HomeFirst Policy Constants ───────────────────────────────────────────────
MAX_LTV_RATIO = 0.80          # Loan-to-Value: max 80% of property value
MAX_FOIR = 0.50               # Fixed Obligation to Income Ratio: max 50%
MIN_INCOME = 10_000           # Minimum monthly income (INR)
MAX_LOAN_AMOUNT = 50_00_000   # Max loan: 50 Lakhs
MIN_LOAN_AMOUNT = 2_00_000    # Min loan: 2 Lakhs
MIN_TENURE_YEARS = 5
MAX_TENURE_YEARS = 20
DEFAULT_INTEREST_RATE = 11.5  # % p.a. (HomeFirst typical range: 11–13%)
SALARIED_RATE = 11.5
SELF_EMPLOYED_RATE = 12.5
DEFAULT_TENURE = 15           # years


def calculate_emi(
    loan_amount: float,
    annual_interest_rate: float = DEFAULT_INTEREST_RATE,
    tenure_years: int = DEFAULT_TENURE,
) -> dict:
    """
    Calculate monthly EMI using the standard reducing-balance formula.

    Args:
        loan_amount: Principal in INR
        annual_interest_rate: Annual interest % (e.g. 11.5)
        tenure_years: Loan tenure in years

    Returns:
        dict with emi, total_payment, total_interest, monthly_rate, tenure_months
    """
    if loan_amount <= 0:
        return {"error": "Loan amount must be positive"}
    if not (MIN_TENURE_YEARS <= tenure_years <= MAX_TENURE_YEARS):
        tenure_years = max(MIN_TENURE_YEARS, min(tenure_years, MAX_TENURE_YEARS))

    r = annual_interest_rate / (12 * 100)   # monthly interest rate
    n = tenure_years * 12                   # total months

    if r == 0:
        emi = loan_amount / n
    else:
        emi = loan_amount * r * (1 + r) ** n / ((1 + r) ** n - 1)

    total_payment = emi * n
    total_interest = total_payment - loan_amount

    return {
        "emi": round(emi, 2),
        "total_payment": round(total_payment, 2),
        "total_interest": round(total_interest, 2),
        "annual_interest_rate": annual_interest_rate,
        "tenure_months": n,
        "tenure_years": tenure_years,
        "loan_amount": loan_amount,
    }


def check_eligibility(
    monthly_income: float,
    property_value: float,
    loan_amount_requested: float,
    employment_status: str,       # "salaried" | "self_employed" | "business"
    existing_emi: float = 0.0,
    tenure_years: int = DEFAULT_TENURE,
) -> dict:
    """
    Check home loan eligibility using HomeFirst-style rule engine.

    Rules applied:
      1. Minimum income check
      2. LTV check  (loan ≤ 80% of property value)
      3. FOIR check (EMI + existing obligations ≤ 50% of income)
      4. Employment type → interest rate selection
      5. Eligible amount = min(requested, LTV-capped, FOIR-capped)

    Returns:
        dict with eligible (bool), approved_amount, reason, emi_details
    """
    reasons = []
    status = employment_status.lower().strip()

    # 1. Employment status → interest rate
    if "self" in status or "business" in status:
        rate = SELF_EMPLOYED_RATE
        emp_label = "Self-Employed/Business"
    else:
        rate = SALARIED_RATE
        emp_label = "Salaried"

    # 2. Minimum income
    if monthly_income < MIN_INCOME:
        return {
            "eligible": False,
            "approved_amount": 0,
            "reason": f"Monthly income ₹{monthly_income:,.0f} is below minimum requirement of ₹{MIN_INCOME:,}.",
            "rejection_code": "LOW_INCOME",
            "emi_details": None,
        }

    # 3. LTV Cap
    max_by_ltv = property_value * MAX_LTV_RATIO
    if loan_amount_requested > max_by_ltv:
        reasons.append(f"Loan capped at 80% LTV: ₹{max_by_ltv:,.0f}")
    loan_after_ltv = min(loan_amount_requested, max_by_ltv)

    # 4. FOIR Check — find max loan affordable
    # Max allowable EMI = (50% of income) - existing EMIs
    max_emi = (monthly_income * MAX_FOIR) - existing_emi
    if max_emi <= 0:
        return {
            "eligible": False,
            "approved_amount": 0,
            "reason": f"Existing EMI obligations ₹{existing_emi:,.0f} already exceed 50% of income. FOIR limit breached.",
            "rejection_code": "FOIR_EXCEEDED",
            "emi_details": None,
        }

    # Max loan from FOIR (reverse EMI formula)
    r = rate / (12 * 100)
    n = tenure_years * 12
    if r == 0:
        max_by_foir = max_emi * n
    else:
        max_by_foir = max_emi * ((1 + r) ** n - 1) / (r * (1 + r) ** n)

    if loan_after_ltv > max_by_foir:
        reasons.append(f"Loan capped by FOIR at ₹{max_by_foir:,.0f}")

    approved = min(loan_after_ltv, max_by_foir, MAX_LOAN_AMOUNT)
    approved = max(approved, 0)

    # Round to nearest 10,000
    approved = math.floor(approved / 10_000) * 10_000

    if approved < MIN_LOAN_AMOUNT:
        return {
            "eligible": False,
            "approved_amount": 0,
            "reason": f"Eligible amount ₹{approved:,.0f} is below minimum loan size of ₹{MIN_LOAN_AMOUNT:,}.",
            "rejection_code": "AMOUNT_TOO_LOW",
            "emi_details": None,
        }

    emi_details = calculate_emi(approved, rate, tenure_years)
    foir_actual = (emi_details["emi"] + existing_emi) / monthly_income * 100

    shortfall_note = ""
    if approved < loan_amount_requested:
        shortfall = loan_amount_requested - approved
        shortfall_note = f" (₹{shortfall:,.0f} less than requested)"

    reason_str = f"Eligible for ₹{approved:,.0f}{shortfall_note}. " + (
        " | ".join(reasons) if reasons else f"All checks passed for {emp_label}."
    )

    return {
        "eligible": True,
        "approved_amount": approved,
        "approved_amount_lakhs": round(approved / 1_00_000, 2),
        "reason": reason_str,
        "rejection_code": None,
        "employment_type": emp_label,
        "interest_rate_applied": rate,
        "foir_percentage": round(foir_actual, 1),
        "max_eligible_amount": math.floor(min(max_by_ltv, max_by_foir, MAX_LOAN_AMOUNT) / 10_000) * 10_000,
        "emi_details": emi_details,
    }


# ─── Tool Schemas for LLM Function Calling ────────────────────────────────────
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "calculate_emi",
            "description": (
                "Calculate the monthly EMI for a home loan. "
                "Use this when the user asks 'what will my EMI be' or wants to know monthly payments."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "loan_amount": {
                        "type": "number",
                        "description": "Loan principal amount in INR (e.g. 1500000 for 15 Lakhs)"
                    },
                    "annual_interest_rate": {
                        "type": "number",
                        "description": "Annual interest rate in percent. Default 11.5 for salaried, 12.5 for self-employed."
                    },
                    "tenure_years": {
                        "type": "integer",
                        "description": "Loan tenure in years (5–20). Default is 15."
                    }
                },
                "required": ["loan_amount"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "check_eligibility",
            "description": (
                "Check if the user is eligible for a home loan and calculate the approved amount. "
                "Call this ONLY when you have collected: monthly_income, property_value, "
                "loan_amount_requested, and employment_status. Do NOT guess missing values."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "monthly_income": {
                        "type": "number",
                        "description": "Monthly take-home income in INR"
                    },
                    "property_value": {
                        "type": "number",
                        "description": "Market value of the property in INR"
                    },
                    "loan_amount_requested": {
                        "type": "number",
                        "description": "Loan amount requested by the user in INR"
                    },
                    "employment_status": {
                        "type": "string",
                        "description": "Employment type: 'salaried', 'self_employed', or 'business'"
                    },
                    "existing_emi": {
                        "type": "number",
                        "description": "Total existing monthly EMI obligations in INR. Default 0."
                    },
                    "tenure_years": {
                        "type": "integer",
                        "description": "Desired loan tenure in years (5–20). Default 15."
                    }
                },
                "required": ["monthly_income", "property_value", "loan_amount_requested", "employment_status"]
            }
        }
    }
]
