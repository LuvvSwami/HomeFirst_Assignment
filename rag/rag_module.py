"""
HomeFirst RAG Module — ChromaDB + sentence-transformers (fully local, free)
Loads mock policy documents and answers FAQ queries via semantic search.
"""

import os
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ─── Mock HomeFirst Policy Documents ──────────────────────────────────────────
POLICY_DOCS = [
    {
        "id": "doc_001",
        "title": "Eligible Documents - Salaried Applicants",
        "content": (
            "For salaried applicants, the following documents are required: "
            "1. KYC documents: Aadhaar Card, PAN Card, Passport or Voter ID. "
            "2. Income proof: Last 3 months salary slips, latest Form 16, and 6 months bank statement. "
            "3. Property documents: Sale agreement, title deed, and approved building plan. "
            "4. Employment proof: Appointment letter or employment certificate from current employer. "
            "HomeFirst accepts both government and private sector salaried employees."
        ),
    },
    {
        "id": "doc_002",
        "title": "Eligible Documents - Self-Employed / Business Owners",
        "content": (
            "For self-employed applicants and business owners: "
            "1. KYC documents: Aadhaar, PAN, and address proof. "
            "2. Income proof: Last 2 years ITR with computation, CA-certified P&L statement and Balance Sheet. "
            "3. Business proof: GST registration, trade license, or partnership deed. "
            "4. Bank statement: Last 12 months bank statement for business account. "
            "5. Property documents: Sale agreement and title documents. "
            "Self-employed applicants typically get an interest rate of 12.5% per annum."
        ),
    },
    {
        "id": "doc_003",
        "title": "HomeFirst Loan Eligibility Criteria",
        "content": (
            "HomeFirst Finance offers home loans under these eligibility norms: "
            "Minimum monthly income: ₹10,000. "
            "Age: 21 to 65 years at loan maturity. "
            "Loan amount: ₹2 Lakhs to ₹50 Lakhs. "
            "Loan tenure: 5 to 20 years. "
            "LTV (Loan-to-Value): Up to 80% of property value. "
            "FOIR (Fixed Obligation to Income Ratio): Maximum 50% — meaning all EMIs together should not exceed 50% of income. "
            "HomeFirst caters to first-time homebuyers in Tier 2 and Tier 3 cities and semi-urban areas."
        ),
    },
    {
        "id": "doc_004",
        "title": "HomeFirst Interest Rates and Charges",
        "content": (
            "HomeFirst home loan interest rates range from 11% to 14% per annum depending on profile. "
            "Salaried employees: starting at 11.5% p.a. "
            "Self-employed and business owners: starting at 12.5% p.a. "
            "Processing fee: 1% to 2% of the loan amount + GST. "
            "Prepayment charges: Nil for floating rate loans (individual borrowers). "
            "Late payment charges: 2% per month on overdue amount. "
            "Loan disbursement is done directly to the property seller or builder."
        ),
    },
    {
        "id": "doc_005",
        "title": "HomeFirst Loan Process and Timeline",
        "content": (
            "The HomeFirst home loan process involves these steps: "
            "Step 1 - Application: Submit online or at a branch with required documents. "
            "Step 2 - Document Verification: Takes 2–3 working days. "
            "Step 3 - Legal and Technical Assessment: Property valuation and legal check, takes 3–5 days. "
            "Step 4 - Credit Assessment: Income evaluation and CIBIL score check. "
            "Step 5 - Sanction Letter: Issued within 7–10 working days of complete application. "
            "Step 6 - Disbursement: Within 2–3 days of signing loan agreement. "
            "HomeFirst also offers doorstep service in many cities."
        ),
    },
    {
        "id": "doc_006",
        "title": "PMAY - Pradhan Mantri Awas Yojana Subsidy",
        "content": (
            "HomeFirst is empanelled under PMAY (Pradhan Mantri Awas Yojana - Credit Linked Subsidy Scheme). "
            "EWS category (income up to ₹3 Lakhs/year): subsidy of 6.5% on loans up to ₹6 Lakhs. "
            "LIG category (income ₹3–6 Lakhs/year): subsidy of 6.5% on loans up to ₹6 Lakhs. "
            "MIG-I (income ₹6–12 Lakhs/year): subsidy of 4% on loans up to ₹9 Lakhs. "
            "MIG-II (income ₹12–18 Lakhs/year): subsidy of 3% on loans up to ₹12 Lakhs. "
            "The subsidy is credited directly to the loan account, reducing the outstanding principal."
        ),
    },
    {
        "id": "doc_007",
        "title": "Balance Transfer - Transfer Your Existing Home Loan",
        "content": (
            "HomeFirst offers Balance Transfer facility to customers with existing home loans from other banks. "
            "Benefits: Lower interest rate, better service, and possible top-up loan. "
            "Eligibility: Minimum 12 months of repayment history with current lender, no defaults. "
            "Documents needed: Foreclosure letter, last 12 months repayment statement, property documents, and KYC. "
            "Processing fee: 0.5% to 1% of the outstanding loan amount. "
            "Balance transfer is processed within 10–15 working days."
        ),
    },
    {
        "id": "doc_008",
        "title": "CIBIL Score and Credit Requirements",
        "content": (
            "HomeFirst considers applicants with CIBIL scores of 650 and above. "
            "Score 750+: Best interest rates and fastest processing. "
            "Score 700–749: Good approval chances with standard rates. "
            "Score 650–699: Approval possible with co-applicant or higher down payment. "
            "Score below 650: Application may be declined; recommend improving credit score first. "
            "HomeFirst also considers applicants with no credit history (new-to-credit) under special programs. "
            "Co-applicant income can be added to improve eligibility."
        ),
    },
    {
        "id": "doc_009",
        "title": "Top-Up Loan on Existing HomeFirst Loan",
        "content": (
            "Existing HomeFirst customers can avail a Top-Up loan on their home loan. "
            "Eligibility: Minimum 12 months of good repayment track record. "
            "Amount: Up to 100% of the original sanctioned loan or as per current property value. "
            "Interest rate: Same as current home loan rate or slightly higher. "
            "Purpose: Home renovation, education, medical emergencies, or any personal need. "
            "Processing: Quick processing within 5–7 working days for existing customers."
        ),
    },
    {
        "id": "doc_010",
        "title": "Frequently Asked Questions - HomeFirst Home Loan",
        "content": (
            "Q: Can I apply jointly with my spouse? Yes, adding a co-applicant can increase eligibility. "
            "Q: Is there any prepayment penalty? No, floating rate home loans have zero prepayment charges. "
            "Q: What is the minimum down payment? Minimum 20% of property value (since LTV max is 80%). "
            "Q: Can NRIs apply? Currently HomeFirst primarily serves resident Indians. "
            "Q: Is there a moratorium period? Yes, up to 3 months EMI holiday may be available at disbursement. "
            "Q: What property types are eligible? Residential plots with construction, under-construction flats, ready-to-move flats, and resale properties. "
            "Q: What if my income is informal or cash-based? HomeFirst considers bank statement-based income assessment for informal income earners."
        ),
    },
]


class HomeFirstRAG:
    """
    Lightweight RAG using ChromaDB + sentence-transformers.
    Falls back to keyword search if ChromaDB is unavailable.
    """

    def __init__(self, persist_dir: str = "./chroma_db"):
        self.persist_dir = persist_dir
        self.collection = None
        self._init_vectordb()

    def _init_vectordb(self):
        try:
            import chromadb
            from chromadb.utils import embedding_functions

            client = chromadb.PersistentClient(path=self.persist_dir)

            # Use sentence-transformers for local embeddings (free, offline)
            ef = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="all-MiniLM-L6-v2"
            )

            self.collection = client.get_or_create_collection(
                name="homefirst_policies",
                embedding_function=ef,
                metadata={"hnsw:space": "cosine"},
            )

            # Populate if empty
            if self.collection.count() == 0:
                self._load_documents()

            logger.info(f"ChromaDB ready with {self.collection.count()} documents.")

        except ImportError:
            logger.warning("ChromaDB/sentence-transformers not installed. Using keyword fallback.")
            self.collection = None
        except Exception as e:
            logger.warning(f"ChromaDB init failed: {e}. Using keyword fallback.")
            self.collection = None

    def _load_documents(self):
        """Load mock policy docs into ChromaDB."""
        self.collection.add(
            ids=[d["id"] for d in POLICY_DOCS],
            documents=[d["content"] for d in POLICY_DOCS],
            metadatas=[{"title": d["title"]} for d in POLICY_DOCS],
        )

    def query(self, question: str, n_results: int = 2) -> str:
        """
        Semantic search. Returns top-k context as a string for LLM injection.
        Falls back to keyword search if ChromaDB unavailable.
        """
        if self.collection is not None:
            try:
                results = self.collection.query(
                    query_texts=[question],
                    n_results=n_results,
                )
                docs = results["documents"][0]
                titles = [m["title"] for m in results["metadatas"][0]]
                context_parts = [f"[{title}]: {doc}" for title, doc in zip(titles, docs)]
                return "\n\n".join(context_parts)
            except Exception as e:
                logger.warning(f"ChromaDB query failed: {e}. Using keyword fallback.")

        # Keyword fallback
        return self._keyword_search(question, n_results)

    def _keyword_search(self, question: str, n_results: int = 2) -> str:
        """Simple keyword-based fallback retrieval."""
        q_lower = question.lower()
        scored = []
        for doc in POLICY_DOCS:
            score = sum(1 for word in q_lower.split() if word in doc["content"].lower())
            scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[:n_results]
        return "\n\n".join(
            f"[{d['title']}]: {d['content']}" for _, d in top if _[0] > 0
        ) or "No relevant policy found."

    def is_policy_question(self, text: str) -> bool:
        """Heuristic: should we do a RAG lookup for this query?"""
        keywords = [
            "document", "eligib", "interest rate", "process", "how long",
            "pmay", "subsidy", "cibil", "credit", "transfer", "top-up", "topup",
            "prepayment", "nri", "salaried", "self employed", "kya chahiye",
            "kitne din", "subsidi", "documents chahiye", "kaagaz", "kagaz",
            "दस्तावेज", "ब्याज", "प्रक्रिया", "पात्रता",
        ]
        t = text.lower()
        return any(k in t for k in keywords)
