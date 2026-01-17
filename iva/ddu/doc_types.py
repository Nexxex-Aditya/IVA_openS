from __future__ import annotations

import re
from enum import Enum
from pathlib import Path
from typing import Any

class DocumentType(str, Enum):
    UNKNOWN = "unknown"
    
    CODE = "code"
    DOCUMENTATION = "documentation"
    API_SPEC = "api_spec"
    TECHNICAL_SPEC = "technical_spec"
    README = "readme"
    
    REPORT = "report"
    PROPOSAL = "proposal"
    CONTRACT = "contract"
    INVOICE = "invoice"
    MEMO = "memo"
    
    DATA = "data"
    SPREADSHEET = "spreadsheet"
    LOG = "log"
    CONFIG = "config"
    
    EMAIL = "email"
    CHAT = "chat"
    MEETING_NOTES = "meeting_notes"
    
    RESEARCH_PAPER = "research_paper"
    ARTICLE = "article"
    PRESENTATION = "presentation"

TYPE_PATTERNS: dict[DocumentType, list[str]] = {
    DocumentType.README: [
        r"^#\s*readme",
        r"^#\s*getting started",
        r"installation",
        r"quick start",
        r"prerequisites",
    ],
    DocumentType.API_SPEC: [
        r"openapi",
        r"swagger",
        r"api reference",
        r"endpoints?",
        r"request/response",
        r"http methods?",
    ],
    DocumentType.TECHNICAL_SPEC: [
        r"^#\s*technical",
        r"architecture",
        r"system design",
        r"implementation",
        r"requirements?",
    ],
    DocumentType.DOCUMENTATION: [
        r"^#\s*documentation",
        r"user guide",
        r"reference",
        r"manual",
        r"how to",
    ],
    DocumentType.REPORT: [
        r"^#\s*report",
        r"executive summary",
        r"findings",
        r"conclusions?",
        r"recommendations?",
    ],
    DocumentType.PROPOSAL: [
        r"^#\s*proposal",
        r"proposed",
        r"budget",
        r"timeline",
        r"deliverables?",
    ],
    DocumentType.CONTRACT: [
        r"agreement",
        r"terms and conditions",
        r"parties",
        r"obligations?",
        r"liability",
    ],
    DocumentType.MEETING_NOTES: [
        r"meeting notes?",
        r"attendees?",
        r"agenda",
        r"action items?",
        r"minutes",
    ],
    DocumentType.RESEARCH_PAPER: [
        r"abstract",
        r"introduction",
        r"methodology",
        r"results?",
        r"discussion",
        r"references?",
        r"bibliography",
    ],
    DocumentType.LOG: [
        r"\d{4}-\d{2}-\d{2}",
        r"\[INFO\]",
        r"\[ERROR\]",
        r"\[DEBUG\]",
        r"timestamp",
    ],
    DocumentType.CONFIG: [
        r"^#.*config",
        r"settings?:",
        r"options?:",
        r"parameters?:",
    ],
    DocumentType.EMAIL: [
        r"^from:",
        r"^to:",
        r"^subject:",
        r"^date:",
    ],
}

EXTENSION_HINTS: dict[str, DocumentType] = {
    ".md": DocumentType.DOCUMENTATION,
    ".rst": DocumentType.DOCUMENTATION,
    ".py": DocumentType.CODE,
    ".js": DocumentType.CODE,
    ".ts": DocumentType.CODE,
    ".java": DocumentType.CODE,
    ".cpp": DocumentType.CODE,
    ".c": DocumentType.CODE,
    ".go": DocumentType.CODE,
    ".rs": DocumentType.CODE,
    ".csv": DocumentType.DATA,
    ".xlsx": DocumentType.SPREADSHEET,
    ".xls": DocumentType.SPREADSHEET,
    ".json": DocumentType.DATA,
    ".yaml": DocumentType.CONFIG,
    ".yml": DocumentType.CONFIG,
    ".toml": DocumentType.CONFIG,
    ".ini": DocumentType.CONFIG,
    ".log": DocumentType.LOG,
    ".eml": DocumentType.EMAIL,
}

def detect_document_type(
    content: str,
    filename: Optional[str] = None
) -> tuple[DocumentType, float]:
    scores: dict[DocumentType, float] = {}
    content_lower = content.lower()
    
    if filename:
        ext = Path(filename).suffix.lower()
        if ext in EXTENSION_HINTS:
            scores[EXTENSION_HINTS[ext]] = scores.get(EXTENSION_HINTS[ext], 0) + 0.3
        
        name_lower = Path(filename).stem.lower()
        if "readme" in name_lower:
            scores[DocumentType.README] = scores.get(DocumentType.README, 0) + 0.5
        elif "config" in name_lower:
            scores[DocumentType.CONFIG] = scores.get(DocumentType.CONFIG, 0) + 0.4
    
    for doc_type, patterns in TYPE_PATTERNS.items():
        for pattern in patterns:
            matches = len(re.findall(pattern, content_lower, re.MULTILINE | re.IGNORECASE))
            if matches > 0:
                score = min(0.15 * matches, 0.5)
                scores[doc_type] = scores.get(doc_type, 0) + score
    
    if not scores:
        return DocumentType.UNKNOWN, 0.0
    
    best_type = max(scores, key=scores.get)
    confidence = min(scores[best_type], 1.0)
    
    return best_type, confidence

def get_type_description(doc_type: DocumentType) -> str:
    descriptions = {
        DocumentType.UNKNOWN: "Unknown document type",
        DocumentType.CODE: "Source code file",
        DocumentType.DOCUMENTATION: "Documentation or guide",
        DocumentType.API_SPEC: "API specification or reference",
        DocumentType.TECHNICAL_SPEC: "Technical specification or design document",
        DocumentType.README: "README or getting started guide",
        DocumentType.REPORT: "Report or analysis document",
        DocumentType.PROPOSAL: "Proposal or project plan",
        DocumentType.CONTRACT: "Contract or legal agreement",
        DocumentType.INVOICE: "Invoice or billing document",
        DocumentType.MEMO: "Memorandum or internal communication",
        DocumentType.DATA: "Data file",
        DocumentType.SPREADSHEET: "Spreadsheet document",
        DocumentType.LOG: "Log file",
        DocumentType.CONFIG: "Configuration file",
        DocumentType.EMAIL: "Email message",
        DocumentType.CHAT: "Chat or conversation log",
        DocumentType.MEETING_NOTES: "Meeting notes or minutes",
        DocumentType.RESEARCH_PAPER: "Research paper or academic article",
        DocumentType.ARTICLE: "Article or blog post",
        DocumentType.PRESENTATION: "Presentation slides",
    }
    return descriptions.get(doc_type, "Unknown")

def get_type_actions(doc_type: DocumentType) -> list[str]:
    actions = {
        DocumentType.README: ["summarize", "extract_setup_steps", "list_features"],
        DocumentType.API_SPEC: ["list_endpoints", "extract_schemas", "generate_client"],
        DocumentType.TECHNICAL_SPEC: ["extract_requirements", "identify_components", "list_dependencies"],
        DocumentType.DOCUMENTATION: ["summarize", "extract_steps", "find_examples"],
        DocumentType.REPORT: ["summarize", "extract_findings", "list_recommendations"],
        DocumentType.PROPOSAL: ["extract_goals", "list_deliverables", "analyze_budget"],
        DocumentType.CONTRACT: ["extract_terms", "identify_obligations", "find_dates"],
        DocumentType.MEETING_NOTES: ["extract_action_items", "list_decisions", "identify_owners"],
        DocumentType.RESEARCH_PAPER: ["summarize", "extract_methodology", "list_references"],
        DocumentType.DATA: ["describe", "summarize_stats", "identify_columns"],
        DocumentType.LOG: ["find_errors", "extract_timeline", "identify_patterns"],
        DocumentType.CONFIG: ["list_settings", "validate", "compare"],
        DocumentType.CODE: ["explain", "find_functions", "identify_dependencies"],
    }
    return actions.get(doc_type, ["summarize", "analyze"])

from typing import Optional