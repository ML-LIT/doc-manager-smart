import base64
import hashlib
import html
import io
import json
import math
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
import pymupdf
import pytesseract
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image
from scipy.sparse import hstack

st.set_page_config(
    page_title="MNNIT Smart Department Document Hub",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

tess_win = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(tess_win):
    pytesseract.pytesseract.tesseract_cmd = tess_win

DB_PATH = "mnnit_hub_v2.db"
UPLOAD_DIR = Path("hub_uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}

META_COLS = [
    "word_count", "has_project_ref", "has_grant_ref", "has_case_id",
    "has_student", "has_faculty", "has_amount", "kw_project", "kw_grant", "kw_ufm",
]

LANG = {
    "English": {
        "title": "MNNIT Smart Department Document Hub",
        "subtitle": "सिद्धिर्भवति कर्मजा • Motilal Nehru National Institute of Technology Allahabad",
        "hub": "📚 Document Hub",
        "upload": "📤 Batch Upload & OCR",
        "analyzer": "🔬 PDF Cropper & Analyzer",
        "web": "🕸️ Interactive Knowledge Web",
        "student_desk": "🎓 Student Academic Desk",
        "faculty_desk": "🧪 Faculty Research & Grant Desk",
        "admin_desk": "🛡️ Governance & Audit Vault",
        "search_ph": "Search by text, roll ID, or dates (e.g., 14/08/2025, August 2025)...",
        "login_hdr": "Institutional Email OTP Gateway",
        "sign_out": "Sign Out",
    },
    "हिन्दी (Hindi)": {
        "title": "एम.एन.एन.आई.टी. स्मार्ट विभागीय दस्तावेज़ केंद्र",
        "subtitle": "सिद्धिर्भवति कर्मजा • मोतीलाल नेहरू राष्ट्रीय प्रौद्योगिकी संस्थान इलाहाबाद",
        "hub": "📚 दस्तावेज़ केंद्र (Hub)",
        "upload": "📤 बैच अपलोड और ओसीआर",
        "analyzer": "🔬 पीडीएफ क्रॉपर और विश्लेषक",
        "web": "🕸️ इंटरैक्टिव नॉलेज वेब",
        "student_desk": "🎓 छात्र शैक्षणिक डेस्क",
        "faculty_desk": "🧪 संकाय अनुसंधान और अनुदान डेस्क",
        "admin_desk": "🛡️ प्रशासन और ऑडिट वॉल्ट",
        "search_ph": "टेक्स्ट, रोल नंबर या तारीख से खोजें (जैसे 14/08/2025, August 2025)...",
        "login_hdr": "संस्थागत ईमेल ओटीपी लॉगिन",
        "sign_out": "लॉग आउट करें",
    },
}

PALETTES = {
    "MNNIT Royal Navy & Gold": {"primary": "#0f2c59", "secondary": "#1e3a8a", "accent": "#d4af37"},
    "Sangam Crimson & Amber": {"primary": "#7f1d1d", "secondary": "#991b1b", "accent": "#f59e0b"},
    "Ganga Emerald & Teal": {"primary": "#064e3b", "secondary": "#065f46", "accent": "#10b981"},
    "Indigo Cyber Slate": {"primary": "#1e1b4b", "secondary": "#312e81", "accent": "#38bdf8"},
}

CATEGORY_GROUPS = {
    "Faculty": [
        "Research Papers", "Patents", "Faculty Evaluations",
        "Conference / FDP Certificates", "Consultancy & Projects",
    ],
    "Department": [
        "Grant Sanction Letters", "Official Notices & Circulars",
        "MoUs & Accreditation", "Committee Minutes",
    ],
    "Students": [
        "Internship Certificates", "Scholarship Forms",
        "B.Tech / M.Tech Project Reports", "Academic Transcripts & Bonafide",
        "UFM / Disciplinary Cases",
    ],
}
ALL_CATEGORIES = [c for cats in CATEGORY_GROUPS.values() for c in cats]
STUDENT_ALLOWED = {
    "Internship Certificates", "Scholarship Forms",
    "B.Tech / M.Tech Project Reports", "Academic Transcripts & Bonafide",
}
CONFIDENTIAL = {"UFM / Disciplinary Cases", "Faculty Evaluations", "Committee Minutes"}

MODEL_TO_HUB = {
    "ufm": ("Students", "UFM / Disciplinary Cases"),
    "projects": ("Students", "B.Tech / M.Tech Project Reports"),
    "internships": ("Students", "Internship Certificates"),
    "scholarships": ("Students", "Scholarship Forms"),
    "transcripts": ("Students", "Academic Transcripts & Bonafide"),
    "grants": ("Department", "Grant Sanction Letters"),
    "circulars": ("Department", "Official Notices & Circulars"),
    "mous": ("Department", "MoUs & Accreditation"),
    "minutes": ("Department", "Committee Minutes"),
    "papers": ("Faculty", "Research Papers"),
    "patents": ("Faculty", "Patents"),
    "evaluations": ("Faculty", "Faculty Evaluations"),
    "conferences": ("Faculty", "Conference / FDP Certificates"),
    "consultancy": ("Faculty", "Consultancy & Projects"),
    "other": ("Department", "Official Notices & Circulars"),
}

MONTH_MAP = {
    "jan": "01", "january": "01", "feb": "02", "february": "02", "mar": "03", "march": "03",
    "apr": "04", "april": "04", "may": "05", "jun": "06", "june": "06", "jul": "07", "july": "07",
    "aug": "08", "august": "08", "sep": "09", "sept": "09", "september": "09",
    "oct": "10", "october": "10", "nov": "11", "november": "11", "dec": "12", "december": "12",
}


def esc(val) -> str:
    # Escape HTML characters so OCR text never breaks container tags
    return html.escape(str(val or ""))


def mnnit_crest_svg(accent="#d4af37"):
    return (
        f'<svg width="56" height="56" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" style="flex-shrink:0;">'
        f'<path d="M50 5 L88 20 V52 C88 74 70 89 50 96 C30 89 12 74 12 52 V20 Z" fill="#0f2c59" stroke="{accent}" stroke-width="5"/>'
        f'<circle cx="50" cy="45" r="20" fill="none" stroke="{accent}" stroke-width="2.5" stroke-dasharray="4 3"/>'
        f'<polygon points="50,23 55,40 72,45 55,50 50,67 45,50 28,45 45,40" fill="{accent}"/>'
        f'<text x="50" y="84" font-size="11" font-weight="bold" fill="#ffffff" text-anchor="middle" font-family="sans-serif">MNNIT</text>'
        f'</svg>'
    )


def campus_hero_svg(primary="#0f2c59", secondary="#1e3a8a", accent="#d4af37"):
    return (
        f'<svg viewBox="0 0 600 210" width="100%" xmlns="http://www.w3.org/2000/svg" style="border-radius:14px;display:block;">'
        f'<defs><linearGradient id="sky" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{primary}"/><stop offset="70%" stop-color="{secondary}"/><stop offset="100%" stop-color="#09152b"/>'
        f'</linearGradient></defs>'
        f'<rect width="600" height="210" fill="url(#sky)"/>'
        f'<circle cx="505" cy="52" r="26" fill="{accent}" opacity="0.85"/>'
        f'<path d="M210 112 Q300 48 390 112 Z" fill="{accent}" opacity="0.92"/>'
        f'<rect x="150" y="112" width="300" height="62" rx="4" fill="#f8fafc"/>'
        f'<rect x="175" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="215" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="255" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="330" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="370" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="410" y="124" width="15" height="50" fill="{primary}"/>'
        f'<rect x="285" y="132" width="30" height="42" rx="14" fill="{accent}"/>'
        f'<path d="M0 178 Q150 166 300 178 T600 178 V210 H0 Z" fill="{accent}" opacity="0.4"/>'
        f'<text x="26" y="38" fill="#ffffff" font-size="15" font-weight="bold" font-family="sans-serif">MNNIT PRAYAGRAJ • DIGITAL ARCHIVE</text>'
        f'<text x="26" y="58" fill="{accent}" font-size="12" font-family="sans-serif">सिद्धिर्भवति कर्मजा • Smart Document Governance</text>'
        f'</svg>'
    )


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        filename TEXT NOT NULL,
        doc_group TEXT NOT NULL,
        category TEXT NOT NULL,
        doc_date TEXT DEFAULT '',
        names TEXT DEFAULT '',
        roll_id TEXT DEFAULT '',
        grant_amt TEXT DEFAULT '',
        ref_no TEXT DEFAULT '',
        raw_text TEXT DEFAULT '',
        confidence REAL DEFAULT 0.0,
        needs_review INTEGER DEFAULT 0,
        is_archived INTEGER DEFAULT 0,
        uploader TEXT NOT NULL,
        current_version INTEGER DEFAULT 1,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        version_num INTEGER NOT NULL,
        file_name TEXT NOT NULL,
        file_path TEXT NOT NULL,
        file_hash TEXT NOT NULL,
        uploaded_by TEXT NOT NULL,
        note TEXT DEFAULT 'Initial upload',
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        src_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        tgt_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        relation TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor TEXT NOT NULL,
        role TEXT NOT NULL,
        action TEXT NOT NULL,
        doc_id INTEGER,
        target TEXT DEFAULT '',
        field_name TEXT DEFAULT '',
        old_val TEXT DEFAULT '',
        new_val TEXT DEFAULT '',
        details TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    """)
    if cur.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0:
        ts = now_utc()
        seeds = [
            ("DOC-01-04 — Grant Sanction Letters", "DOC-01-04.pdf", "Department", "Grant Sanction Letters",
             "2025-08-14", "Nidra Vaidya (FAC-001)", "", "INR 175,000", "DOC-01-04 / GRT-001",
             "Document reference: DOC-01-04 | Date: 2025-08-14 (14/08/2025, August 2025) | Faculty: Nidra Vaidya (FAC-001) | Project reference: PRJ-001 | Grant reference: GRT-001 | Budget: INR 175,000",
             0.976, 0, "dracad@mnnit.ac.in", "seed_h1"),
            ("DOC-01-03 — Patents", "DOC-01-03.pdf", "Faculty", "Patents",
             "2024-09-01", "Nidra Vaidya (FAC-001)", "", "", "DOC-01-03 / SYN-PAT-001",
             "Document reference: DOC-01-03 | Date: 2024-09-01 | Faculty: Nidra Vaidya (FAC-001) | Project reference: PRJ-001 | Application reference: SYN-PAT-001",
             0.955, 0, "hcsed@mnnit.ac.in", "seed_h2"),
            ("DOC-03-14 — B.Tech / M.Tech Project Reports", "DOC-03-14.pdf", "Students", "B.Tech / M.Tech Project Reports",
             "2023-09-03", "Mitesh Nagar (FAC-003); Ayush Bhatia (20263031)", "20263031", "", "DOC-03-14 / PRJ-003",
             "Document reference: DOC-03-14 | Date: 2023-09-03 | Project reference: PRJ-003 | Student: Ayush Bhatia (20263031) | Supervisor: Mitesh Nagar (FAC-003) | BTech Final Project Prototype",
             0.991, 0, "dracad@mnnit.ac.in", "seed_h3"),
            ("DOC-04-11 — Scholarship Forms", "DOC-04-11.pdf", "Students", "Scholarship Forms",
             "2025-07-19", "Ayush Bhatia (20263031)", "20263031", "INR 50,000", "DOC-04-11 / SCH-2025",
             "Document reference: DOC-04-11 | Date: 2025-07-19 | Student: Ayush Bhatia (20263031) | Merit-cum-Means Scholarship Sanction Form | Amount: INR 50,000",
             0.964, 0, "dracad@mnnit.ac.in", "seed_h4"),
            ("DOC-07-15 — UFM / Disciplinary Cases", "DOC-07-15.pdf", "Students", "UFM / Disciplinary Cases",
             "2025-11-21", "Exam Disciplinary Committee", "20263031", "", "SYN-UFM-002",
             "Case ID: SYN-UFM-002 | Date: 2025-11-21 | Student ID: 20263031 | Disciplinary UFM standing committee warning notice.",
             0.987, 0, "divyak@mnnit.ac.in", "seed_h5"),
        ]
        for title, fname, grp, cat, dt, names, roll, amt, ref, txt, conf, rev, upl, fhash in seeds:
            cur.execute(
                "INSERT INTO documents (title, filename, doc_group, category, doc_date, names, roll_id, grant_amt, ref_no, raw_text, confidence, needs_review, is_archived, uploader, current_version, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,?,1,?)",
                (title, fname, grp, cat, dt, names, roll, amt, ref, txt, conf, rev, upl, ts),
            )
            did = cur.lastrowid
            local_ds = os.path.join("dataset", fname)
            cur.execute(
                "INSERT INTO versions (doc_id, version_num, file_name, file_path, file_hash, uploaded_by, note, created_at) VALUES (?,1,?,?,?,?,?,?)",
                (did, fname, local_ds if os.path.exists(local_ds) else "", fhash, upl, "Initial record (v1)", ts),
            )
        cur.execute("INSERT INTO links (src_id, tgt_id, relation) VALUES (1, 2, 'Funded Patent')")
        cur.execute("INSERT INTO links (src_id, tgt_id, relation) VALUES (1, 3, 'Project Output')")
        cur.execute("INSERT INTO links (src_id, tgt_id, relation) VALUES (3, 4, 'Student Record')")
    conn.commit()
    conn.close()


def log_audit(actor, role, action, doc_id=None, target="", field_name="", old_val="", new_val="", details=""):
    conn = get_conn()
    conn.execute(
        "INSERT INTO audit_logs (actor, role, action, doc_id, target, field_name, old_val, new_val, details, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (actor, role, action, doc_id, target, field_name, str(old_val), str(new_val), details, now_utc()),
    )
    conn.commit()
    conn.close()


@st.cache_resource
def load_ensemble():
    if os.path.exists("doc_ensemble_model.pkl"):
        return joblib.load("doc_ensemble_model.pkl")
    return None


def extract_text_from_file(file_path: str):
    ext = os.path.splitext(file_path)[1].lower()
    page_texts = []
    if ext in IMAGE_EXTS:
        img = Image.open(file_path).convert("L")
        page_texts.append(pytesseract.image_to_string(img, lang="eng").strip())
    elif ext == ".pdf":
        pdf = pymupdf.open(file_path)
        for i in range(len(pdf)):
            pix = pdf[i].get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples).convert("L")
            txt = pytesseract.image_to_string(img, lang="eng").strip()
            if not txt:
                txt = pdf[i].get_text("text").strip()
            page_texts.append(txt)
        pdf.close()
    return "\n".join(page_texts), max(1, len(page_texts))


def extract_single_features(text: str):
    def get_field(pat):
        m = re.search(r"(?:" + pat + r")\s*:\s*([^\n]+)", text, flags=re.I)
        return m.group(1).strip() if m else ""

    doc_ref = get_field(r"Document reference")
    doc_date_raw = get_field(r"Date")
    project_ref = get_field(r"Project reference")
    grant_ref = get_field(r"Grant reference|Allocation ID")
    case_id = get_field(r"Case ID")
    student_info = get_field(r"Student|Student ID")
    faculty_info = get_field(r"Supervisor|Faculty")
    amount_raw = get_field(r"Amount|Budget")

    iso = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", doc_date_raw)
    doc_date = iso.group(1) if iso else doc_date_raw
    digits = re.sub(r"[^\d]", "", amount_raw)
    amount_inr = int(digits) if digits else 0
    all_ids = sorted(set(re.findall(r"\b(?:DOC|PRJ|GRT|REC|FAC|SYN)(?:-[A-Z0-9]+)+\b", text.upper())))

    meta_row = {
        "word_count": len(text.split()),
        "has_project_ref": 1 if project_ref else 0,
        "has_grant_ref": 1 if grant_ref else 0,
        "has_case_id": 1 if case_id else 0,
        "has_student": 1 if student_info else 0,
        "has_faculty": 1 if faculty_info else 0,
        "has_amount": 1 if amount_inr > 0 else 0,
        "kw_project": len(re.findall(r"\b(btech|project|prototype|methodology|supervisor)\b", text, re.I)),
        "kw_grant": len(re.findall(r"\b(grant|allocation|financial year|expenditure|budget)\b", text, re.I)),
        "kw_ufm": len(re.findall(r"\b(disciplinary|ufm|unauthorized|invigilator|committee|warning)\b", text, re.I)),
    }
    extracted = {
        "doc_ref": doc_ref, "doc_date": doc_date, "project_ref": project_ref,
        "grant_ref": grant_ref, "case_id": case_id, "student_info": student_info,
        "faculty_info": faculty_info, "amount_raw": amount_raw, "amount_inr": amount_inr,
        "all_ids": all_ids,
    }
    return extracted, meta_row


def predict_document(file_path: str, threshold: float = 0.65):
    raw_text, _ = extract_text_from_file(file_path)
    extracted, meta_row = extract_single_features(raw_text)
    bundle = load_ensemble()
    if bundle is not None:
        vec = bundle["vectorizer"].transform([raw_text])
        X = hstack([vec, pd.DataFrame([meta_row])[bundle["meta_cols"]].values]).tocsr()
        raw_pred = str(bundle["model"].predict(X)[0]).lower()
        confidence = round(float(bundle["model"].predict_proba(X)[0].max()), 3)
        engine = "VotingClassifier (.pkl)"
    else:
        tl = raw_text.lower()
        if "disciplinary" in tl or "ufm" in tl or extracted["case_id"]:
            raw_pred, confidence = "ufm", 0.88
        elif "btech" in tl or extracted["project_ref"]:
            raw_pred, confidence = "projects", 0.86
        elif "internship" in tl:
            raw_pred, confidence = "internships", 0.85
        elif "scholarship" in tl:
            raw_pred, confidence = "scholarships", 0.85
        elif "patent" in tl:
            raw_pred, confidence = "patents", 0.85
        elif "grant" in tl or extracted["grant_ref"]:
            raw_pred, confidence = "grants", 0.86
        else:
            raw_pred, confidence = "other", 0.55
        engine = "Rule Fallback"

    tl = raw_text.lower()
    if raw_pred == "other":
        if "patent" in tl:
            raw_pred = "patents"
        elif "internship" in tl:
            raw_pred = "internships"
        elif "scholarship" in tl:
            raw_pred = "scholarships"
        elif "transcript" in tl or "bonafide" in tl:
            raw_pred = "transcripts"
        elif "journal" in tl or "research paper" in tl:
            raw_pred = "papers"

    doc_group, hub_cat = MODEL_TO_HUB.get(raw_pred, ("Department", "Official Notices & Circulars"))
    needs_review = int(confidence < threshold or len(raw_text.strip()) < 20)
    roll = ""
    if extracted["student_info"]:
        m = re.search(r"\b(20[0-2]\d\d{4}|\d{2}[A-Z]{2,4}\d{3})\b", extracted["student_info"])
        roll = m.group(1) if m else extracted["student_info"]

    names = "; ".join([x for x in [extracted["faculty_info"], extracted["student_info"]] if x])
    ref = next((x for x in [extracted["doc_ref"], extracted["project_ref"], extracted["grant_ref"], extracted["case_id"]] if x), "")
    grant_amt = (extracted["amount_raw"] or f"INR {extracted['amount_inr']:,}") if extracted["amount_inr"] > 0 else ""
    title = f"{extracted['doc_ref']} — {hub_cat}" if extracted["doc_ref"] else Path(file_path).stem.replace("_", " ").title()

    return {
        "title": title, "doc_group": doc_group, "category": hub_cat,
        "doc_date": extracted["doc_date"], "names": names, "roll_id": roll,
        "grant_amt": grant_amt, "ref_no": ref, "raw_text": raw_text,
        "confidence": confidence, "needs_review": needs_review,
        "all_ids": extracted["all_ids"], "engine": engine,
    }


def analyze_document_structure(text: str):
    words = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
    stop = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "not", "sample", "synthetic", "official", "record", "document", "reference"}
    filtered = [w for w in words if w not in stop]
    top_terms = pd.Series(filtered).value_counts().head(8).to_dict() if filtered else {}
    dates = re.findall(r"\b(?:20\d{2}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/20\d{2})\b", text)
    amounts = re.findall(r"\b(?:INR|Rs\.?)\s*[\d,]+(?:\.\d+)?\b", text, flags=re.I)
    ids = sorted(set(re.findall(r"\b(?:DOC|PRJ|GRT|REC|FAC|SYN)(?:-[A-Z0-9]+)+\b", text.upper())))
    rolls = sorted(set(re.findall(r"\b(?:20[0-2]\d\d{4}|\d{2}[A-Z]{2,4}\d{3})\b", text.upper())))
    readability_score = round(min(100.0, max(10.0, (len(set(filtered)) / max(1, len(filtered))) * 100)), 1)
    return {
        "word_count": len(text.split()),
        "line_count": len(text.splitlines()),
        "lexical_richness_pct": readability_score,
        "dates": sorted(set(dates)),
        "amounts": sorted(set(amounts)),
        "ids": ids,
        "rolls": rolls,
        "top_terms": top_terms,
    }


def date_query_tokens(q: str):
    toks = [q.strip().lower()]
    m = re.search(r"\b(\d{1,2})[-/](\d{1,2})[-/](20\d{2})\b", q)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        toks.extend([f"{y}-{mo:02d}-{d:02d}", f"{d:02d}/{mo:02d}/{y}"])
    m = re.search(r"\b([a-zA-Z]+)\s+(20\d{2})\b", q)
    if m and m.group(1).lower() in MONTH_MAP:
        mo = MONTH_MAP[m.group(1).lower()]
        toks.extend([f"{m.group(2)}-{mo}", f"{mo}/{m.group(2)}"])
    return list(dict.fromkeys(toks))


def highlight_snippet(text: str, query: str) -> str:
    clean = " ".join(text.split())
    snippet = (clean[:145] + "...") if len(clean) > 145 else clean
    if not query.strip():
        return esc(snippet)
    for t in date_query_tokens(query):
        idx = clean.lower().find(t)
        if idx != -1:
            s, e = max(0, idx - 40), min(len(clean), idx + len(t) + 70)
            raw_sub = clean[s:e]
            escaped_sub = esc(raw_sub)
            highlighted = re.sub(re.escape(esc(t)), lambda m: f"<mark>{m.group(0)}</mark>", escaped_sub, flags=re.I)
            return ("..." if s > 0 else "") + highlighted + ("..." if e < len(clean) else "")
    return esc(snippet)


# ---------------- INITIALIZE & STUDIO SIDEBAR ----------------
init_db()
for k, v in [
    ("user", None), ("open_doc", None), ("zoom", 1.0), ("rot", 0),
    ("lang", "English"), ("dark_mode", False), ("palette", "MNNIT Royal Navy & Gold"),
]:
    if k not in st.session_state:
        st.session_state[k] = v

with st.sidebar:
    st.markdown("### 🎨 Studio Controls")
    c_l1, c_l2 = st.columns(2)
    st.session_state.lang = c_l1.selectbox("🌐 Language", list(LANG.keys()), index=list(LANG.keys()).index(st.session_state.lang))
    st.session_state.dark_mode = c_l2.toggle("🌙 Dark Mode", value=st.session_state.dark_mode)
    st.session_state.palette = st.selectbox("🎨 Theme Palette", list(PALETTES.keys()), index=list(PALETTES.keys()).index(st.session_state.palette))

T = LANG[st.session_state.lang]
PAL = PALETTES[st.session_state.palette]
IS_DARK = st.session_state.dark_mode

bg_main = "#0b1120" if IS_DARK else "#f4f7fb"
bg_card = "#111827" if IS_DARK else "#ffffff"
fg_text = "#f1f5f9" if IS_DARK else "#0f172a"
fg_muted = "#94a3b8" if IS_DARK else "#475569"
border_c = "#1e293b" if IS_DARK else "#e2e8f0"

# Top-level CSS & Banner (zero leading spaces so Markdown never renders raw tags)
st.markdown(
    f"<style>"
    f".stApp {{ background-color: {bg_main}; color: {fg_text}; }}"
    f"section[data-testid='stSidebar'] {{ background-color: {bg_card}; border-right: 1px solid {border_c}; }}"
    f".stMarkdown, .stText, p, label, h1, h2, h3, h4 {{ color: {fg_text} !important; }}"
    f".mnnit-banner {{ background: linear-gradient(135deg, {PAL['primary']} 0%, {PAL['secondary']} 75%, #09152b 100%); padding: 1rem 1.4rem; border-radius: 16px; border-bottom: 4px solid {PAL['accent']}; margin-bottom: 1.2rem; display: flex; align-items: center; justify-content: space-between; gap: 12px; }}"
    f".mnnit-banner h2 {{ color: #ffffff !important; margin: 0; font-size: 1.3rem; line-height: 1.3; }}"
    f".mnnit-banner .sub {{ color: {PAL['accent']} !important; font-size: 0.83rem; margin-top: 3px; }}"
    f".badge-pill {{ background: {PAL['accent']}; color: #081c36 !important; font-weight: 800; padding: 0.3rem 0.8rem; border-radius: 999px; font-size: 0.76rem; white-space: nowrap; }}"
    f".hub-card {{ background: {bg_card}; border: 1px solid {border_c}; border-left: 5px solid {PAL['accent']}; border-radius: 12px; padding: 0.85rem 1.1rem; margin-bottom: 0.55rem; word-wrap: break-word; overflow-wrap: break-word; }}"
    f".muted {{ color: {fg_muted} !important; font-size: 0.83rem; }}"
    f"mark {{ background: {PAL['accent']}; color: #081c36; padding: 0 4px; border-radius: 4px; font-weight: 700; }}"
    f"</style>"
    f"<div class='mnnit-banner'>"
    f"<div style='display:flex;align-items:center;gap:14px;'>{mnnit_crest_svg(PAL['accent'])}<div><h2>{esc(T['title'])}</h2><div class='sub'>{esc(T['subtitle'])}</div></div></div>"
    f"<div class='badge-pill'>PRAYAGRAJ • EST. 1961</div>"
    f"</div>",
    unsafe_allow_html=True,
)


# ---------------- LOGIN GATEWAY ----------------
if st.session_state.user is None:
    col_art, col_auth = st.columns([1.05, 1.15], gap="large")
    with col_art:
        st.markdown(campus_hero_svg(PAL["primary"], PAL["secondary"], PAL["accent"]), unsafe_allow_html=True)
        st.markdown(
            "<div class='hub-card' style='margin-top:0.8rem;'>"
            "<b>✨ Role-Tailored Workspaces</b><br>"
            "<span class='muted'>• <b>Student Mode:</b> Scholarships, Internships &amp; B.Tech Projects only (UFM &amp; Faculty records blocked).<br>"
            "• <b>Faculty Mode:</b> Research Papers, Patents &amp; Grant Tracker.<br>"
            "• <b>Admin / Staff Mode:</b> Batch OCR, PDF Cropper &amp; Analyzer, Knowledge Web &amp; Audit Vault.</span>"
            "</div>",
            unsafe_allow_html=True,
        )

    with col_auth:
        st.subheader(T["login_hdr"])
        role = st.radio("Select Institutional Role", ["Student", "Faculty", "Staff", "Admin", "Viewer"], horizontal=True)
        defaults = {
            "Student": "ayush.20263031@mnnit.ac.in",
            "Faculty": "hcsed@mnnit.ac.in",
            "Staff": "dracad@mnnit.ac.in",
            "Admin": "director@mnnit.ac.in",
            "Viewer": "evaluator@aicte-india.org",
        }
        email_in = st.text_input("Email Address", value=defaults[role])
        if st.button("Send Verification OTP", type="primary", use_container_width=True):
            em = email_in.strip().lower()
            if role == "Student" and not re.match(r"^(?:[a-z0-9._-]+\.)?20[0-2]\d\d{4}@mnnit\.ac\.in$", em):
                st.error("Student email must follow firstname.<8-digit-reg-no>@mnnit.ac.in (e.g., ayush.20263031@mnnit.ac.in).")
            elif role in {"Admin", "Faculty", "Staff"} and not em.endswith("@mnnit.ac.in"):
                st.error(f"{role} login strictly requires an @mnnit.ac.in address.")
            else:
                code = f"{secrets.randbelow(1000000):06d}"
                st.session_state.otp = code
                st.session_state.pending = {"email": em, "role": role.lower()}
                st.success(f"OTP generated for **{em}** — Demo Code: `{code}`")

        if st.session_state.get("otp"):
            entered = st.text_input("Enter 6-Digit OTP", max_chars=6)
            if st.button("Verify & Enter Hub", use_container_width=True):
                if entered.strip() == st.session_state.otp:
                    u = st.session_state.pending
                    m = re.search(r"(20[0-2]\d\d{4})", u["email"])
                    u["reg_no"] = m.group(1) if m else ""
                    st.session_state.user = u
                    st.session_state.otp = None
                    log_audit(u["email"], u["role"], "LOGIN_VERIFIED", target=u["role"].upper())
                    st.rerun()
                else:
                    st.error("Invalid OTP.")
    st.stop()


# ---------------- AUTHENTICATED SIDEBAR ----------------
user = st.session_state.user
role = user["role"]

with st.sidebar:
    st.divider()
    st.markdown(f"**👤 `{user['email']}`**")
    st.caption(f"Mode: **{role.upper()}**" + (f" • Roll: `{user['reg_no']}`" if user["reg_no"] else ""))

    if role == "student":
        nav_items = [T["student_desk"], T["hub"], T["analyzer"], T["web"]]
    elif role == "faculty":
        nav_items = [T["faculty_desk"], T["hub"], T["upload"], T["analyzer"], T["web"]]
    elif role == "staff":
        nav_items = [T["hub"], T["upload"], T["analyzer"], T["web"], T["admin_desk"]]
    elif role == "admin":
        nav_items = [T["hub"], T["upload"], T["analyzer"], T["web"], T["faculty_desk"], T["admin_desk"]]
    else:
        nav_items = [T["hub"], T["web"]]

    page = st.radio("Workspace", nav_items, label_visibility="collapsed")
    st.divider()
    if st.button(T["sign_out"], use_container_width=True):
        log_audit(user["email"], role, "LOGOUT")
        st.session_state.user = None
        st.session_state.open_doc = None
        st.rerun()


def query_docs(search_q="", grp="ALL", cat="ALL", status="ACTIVE"):
    conn = get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM documents ORDER BY updated_at DESC").fetchall()]
    conn.close()
    res = []
    for d in rows:
        if role == "student":
            if d["is_archived"] or d["doc_group"] != "Students" or d["category"] not in STUDENT_ALLOWED:
                continue
            if d["roll_id"] and user["reg_no"] and d["roll_id"].lower() != user["reg_no"].lower():
                continue
        elif role == "viewer":
            if d["is_archived"] or d["category"] in CONFIDENTIAL:
                continue
        else:
            if status == "ACTIVE" and d["is_archived"]:
                continue
            if status == "ARCHIVED" and not d["is_archived"]:
                continue
            if status == "NEEDS_REVIEW" and (d["is_archived"] or not d["needs_review"]):
                continue

        if grp != "ALL" and d["doc_group"] != grp:
            continue
        if cat != "ALL" and d["category"] != cat:
            continue
        if search_q.strip():
            toks = date_query_tokens(search_q)
            hay = f"{d['title']} {d['filename']} {d['doc_date']} {d['names']} {d['roll_id']} {d['grant_amt']} {d['ref_no']} {d['raw_text']}".lower()
            if not any(t in hay for t in toks):
                continue
        res.append(d)
    return res


# ---------------- SPLIT-SCREEN VIEWER ----------------
if st.session_state.open_doc is not None:
    did = st.session_state.open_doc
    conn = get_conn()
    doc_r = conn.execute("SELECT * FROM documents WHERE id=?", (did,)).fetchone()
    vers = [dict(v) for v in conn.execute("SELECT * FROM versions WHERE doc_id=? ORDER BY version_num DESC", (did,)).fetchall()]
    dlogs = [dict(l) for l in conn.execute("SELECT * FROM audit_logs WHERE doc_id=? ORDER BY id DESC", (did,)).fetchall()]
    conn.close()

    if not doc_r:
        st.session_state.open_doc = None
        st.rerun()
    doc = dict(doc_r)

    b1, b2, b3 = st.columns([2, 1, 1])
    if b1.button("← Back"):
        st.session_state.open_doc = None
        st.session_state.zoom = 1.0
        st.session_state.rot = 0
        st.rerun()

    if role in {"admin", "faculty", "staff"}:
        if b2.button("Restore" if doc["is_archived"] else "Archive"):
            new_arch = 0 if doc["is_archived"] else 1
            conn = get_conn()
            conn.execute("UPDATE documents SET is_archived=?, updated_at=? WHERE id=?", (new_arch, now_utc(), did))
            conn.commit()
            conn.close()
            log_audit(user["email"], role, "ARCHIVE_TOGGLE", did, doc["title"], "is_archived", doc["is_archived"], new_arch)
            st.rerun()

    if role == "admin":
        if b3.button("🗑️ Delete Permanently", type="primary"):
            conn = get_conn()
            conn.execute("DELETE FROM documents WHERE id=?", (did,))
            conn.commit()
            conn.close()
            log_audit(user["email"], "admin", "DOCUMENT_DELETED", did, doc["title"], details=f"Deleted Doc #{did}")
            st.session_state.open_doc = None
            st.rerun()

    left, right = st.columns([1.15, 0.85], gap="large")
    with left:
        st.subheader(f"📄 {doc['title']} (v{doc['current_version']})")
        sel_v = st.selectbox("Version", [v["version_num"] for v in vers], format_func=lambda n: f"Version v{n}")
        ver_obj = next(v for v in vers if v["version_num"] == sel_v)

        z1, z2, z3, z4 = st.columns(4)
        if z1.button("Zoom +"):
            st.session_state.zoom = min(2.5, st.session_state.zoom + 0.25)
        if z2.button("Zoom −"):
            st.session_state.zoom = max(0.5, st.session_state.zoom - 0.25)
        if z3.button("Rotate 90°"):
            st.session_state.rot = (st.session_state.rot + 90) % 360
        if z4.button("Reset"):
            st.session_state.zoom = 1.0
            st.session_state.rot = 0

        fp = Path(ver_obj["file_path"]) if ver_obj["file_path"] else None
        if fp and fp.exists():
            raw = fp.read_bytes()
            st.download_button(f"⬇️ Download v{sel_v}", raw, file_name=ver_obj["file_name"])
            if fp.suffix.lower() == ".pdf":
                b64 = base64.b64encode(raw).decode()
                st.markdown(f"<iframe src='data:application/pdf;base64,{b64}' width='100%' height='500'></iframe>", unsafe_allow_html=True)
            else:
                im = Image.open(fp)
                if st.session_state.rot:
                    im = im.rotate(-st.session_state.rot, expand=True)
                st.image(im, width=int(500 * st.session_state.zoom))
        else:
            st.code(doc["raw_text"])

        if role in {"admin", "faculty", "staff"}:
            with st.form("ver_up"):
                nv = st.file_uploader(f"Upload Newer Version (v{doc['current_version']+1})", type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "webp"])
                note = st.text_input("Version Note", "Updated scan quality")
                if st.form_submit_button("Save Version") and nv:
                    b = nv.getvalue()
                    nxt = doc["current_version"] + 1
                    dest = UPLOAD_DIR / f"{secrets.token_hex(4)}_v{nxt}_{nv.name}"
                    dest.write_bytes(b)
                    conn = get_conn()
                    conn.execute("INSERT INTO versions (doc_id, version_num, file_name, file_path, file_hash, uploaded_by, note, created_at) VALUES (?,?,?,?,?,?,?,?)",
                                 (did, nxt, nv.name, str(dest), hashlib.sha256(b).hexdigest(), user["email"], note, now_utc()))
                    conn.execute("UPDATE documents SET current_version=?, updated_at=? WHERE id=?", (nxt, now_utc(), did))
                    conn.commit()
                    conn.close()
                    log_audit(user["email"], role, "VERSION_UPLOADED", did, doc["title"], "version", f"v{nxt-1}", f"v{nxt}", note)
                    st.rerun()

    with right:
        st.subheader("Metadata & Inline Editor")
        can_edit = role in {"admin", "faculty", "staff"}
        with st.form("meta_form"):
            ed_title = st.text_input("Title", doc["title"], disabled=not can_edit)
            ed_grp = st.selectbox("Group", list(CATEGORY_GROUPS.keys()), index=list(CATEGORY_GROUPS.keys()).index(doc["doc_group"]), disabled=not can_edit)
            ed_cat = st.selectbox("Category", ALL_CATEGORIES, index=ALL_CATEGORIES.index(doc["category"]), disabled=not can_edit)
            ed_dt = st.text_input("Date", doc["doc_date"], disabled=not can_edit)
            ed_nm = st.text_input("Names", doc["names"], disabled=not can_edit)
            ed_rl = st.text_input("Roll ID", doc["roll_id"], disabled=not can_edit)
            ed_gr = st.text_input("Grant Amount", doc["grant_amt"], disabled=not can_edit)
            ed_rf = st.text_input("Reference No", doc["ref_no"], disabled=not can_edit)
            ed_rv = st.checkbox("Needs Review", bool(doc["needs_review"]), disabled=not can_edit)
            if can_edit and st.form_submit_button("Save Changes", type="primary"):
                changes = {
                    "title": ed_title, "doc_group": ed_grp, "category": ed_cat,
                    "doc_date": ed_dt, "names": ed_nm, "roll_id": ed_rl,
                    "grant_amt": ed_gr, "ref_no": ed_rf, "needs_review": int(ed_rv),
                }
                conn = get_conn()
                for k, new_v in changes.items():
                    if str(doc[k]) != str(new_v):
                        conn.execute(f"UPDATE documents SET {k}=?, updated_at=? WHERE id=?", (new_v, now_utc(), did))
                        log_audit(user["email"], role, "FIELD_UPDATED", did, doc["title"], k, doc[k], new_v)
                conn.commit()
                conn.close()
                st.success("Updated & logged!")
                st.rerun()

        if can_edit and dlogs:
            st.markdown("#### 🕒 Edit History")
            for lg in dlogs:
                if lg["field_name"]:
                    st.caption(f"**{lg['created_at']}** • `{lg['actor']}` edited `{lg['field_name']}`: `{lg['old_val']}` → `{lg['new_val']}`")
                else:
                    st.caption(f"**{lg['created_at']}** • `{lg['actor']}` — **{lg['action']}**")
    st.stop()


# ---------------- STUDENT ACADEMIC DESK ----------------
if page == T["student_desk"]:
    st.subheader(f"🎓 Student Academic & Scholarship Desk — Roll `{user['reg_no'] or 'Verified Student'}`")
    st.info("🔒 **Privacy Shield Active:** Only your Scholarships, Internships, B.Tech/M.Tech Projects & Transcripts are accessible. Confidential UFM notices and Faculty records are hidden.")

    s_docs = query_docs()
    sch = [d for d in s_docs if d["category"] == "Scholarship Forms"]
    prj = [d for d in s_docs if d["category"] == "B.Tech / M.Tech Project Reports"]
    trn = [d for d in s_docs if d["category"] in {"Internship Certificates", "Academic Transcripts & Bonafide"}]

    m1, m2, m3 = st.columns(3)
    m1.metric("Active Scholarships", len(sch), "Verified")
    m2.metric("Project Reports", len(prj), "MNNIT Archive")
    m3.metric("Internships & Transcripts", len(trn), "Ready")

    tab_sch, tab_prj, tab_self = st.tabs(["💰 My Scholarships", "🚀 My Projects & Internships", "📤 Submit Student Document"])
    with tab_sch:
        if not sch:
            st.write("No scholarship records found for your roll number.")
        for d in sch:
            st.markdown(
                f"<div class='hub-card'><b>{esc(d['title'])}</b> • Amount: <code>{esc(d['grant_amt'] or 'Sanctioned')}</code> • Date: <code>{esc(d['doc_date'])}</code><br>"
                f"<span class='muted'>{esc(d['raw_text'][:150])}...</span></div>",
                unsafe_allow_html=True,
            )
            if st.button("View Scholarship Letter", key=f"st_s_{d['id']}"):
                st.session_state.open_doc = d["id"]
                st.rerun()

    with tab_prj:
        for d in prj + trn:
            st.markdown(
                f"<div class='hub-card'><b>{esc(d['title'])}</b> ({esc(d['category'])}) • Date: <code>{esc(d['doc_date'])}</code><br>"
                f"<span class='muted'>{esc(d['raw_text'][:150])}...</span></div>",
                unsafe_allow_html=True,
            )
            if st.button("Open Record", key=f"st_p_{d['id']}"):
                st.session_state.open_doc = d["id"]
                st.rerun()

    with tab_self:
        st_file = st.file_uploader("Upload Internship Certificate / Scholarship Form (PDF or Image)", type=["pdf", "png", "jpg", "jpeg"], key="st_up")
        st_cat = st.selectbox("Document Category", sorted(STUDENT_ALLOWED))
        if st_file and st.button("Submit to Portfolio", type="primary"):
            raw = st_file.getvalue()
            dest = UPLOAD_DIR / f"{secrets.token_hex(4)}_{st_file.name}"
            dest.write_bytes(raw)
            txt, _ = extract_text_from_file(str(dest))
            conn = get_conn()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO documents (title, filename, doc_group, category, doc_date, names, roll_id, grant_amt, ref_no, raw_text, confidence, needs_review, is_archived, uploader, current_version, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,1.0,0,0,?,1,?)",
                (f"{st_file.name} — {st_cat}", st_file.name, "Students", st_cat, now_utc()[:10], user["email"], user["reg_no"], "", "STU-SUB", txt or "Student submission", user["email"], now_utc()),
            )
            nid = cur.lastrowid
            cur.execute("INSERT INTO versions (doc_id, version_num, file_name, file_path, file_hash, uploaded_by, note, created_at) VALUES (?,1,?,?,?,?,?,?)",
                        (nid, st_file.name, str(dest), hashlib.sha256(raw).hexdigest(), user["email"], "Student self-upload", now_utc()))
            conn.commit()
            conn.close()
            log_audit(user["email"], "student", "STUDENT_UPLOAD", nid, st_file.name, details=st_cat)
            st.success("Submitted to your verified portfolio!")
            st.rerun()


# ---------------- FACULTY RESEARCH & GRANT DESK ----------------
elif page == T["faculty_desk"]:
    st.subheader("🧪 Faculty Research, Patents & Grant Portfolio")
    all_d = query_docs()
    fac_docs = [d for d in all_d if d["doc_group"] == "Faculty" or d["category"] == "Grant Sanction Letters"]
    grants = [d for d in fac_docs if d["category"] == "Grant Sanction Letters"]
    patents = [d for d in fac_docs if d["category"] == "Patents"]
    papers = [d for d in fac_docs if d["category"] == "Research Papers"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Research Records", len(fac_docs))
    c2.metric("Sanctioned Grants", len(grants))
    c3.metric("Patents Filed", len(patents))
    c4.metric("Research Papers", len(papers))

    for d in fac_docs:
        st.markdown(
            f"<div class='hub-card'><b>{esc(d['title'])}</b> • <code>{esc(d['category'])}</code> • {esc(d['names'])}<br>"
            f"<span class='muted'>Grant/Ref: {esc(d['grant_amt'] or d['ref_no'])} • Date: {esc(d['doc_date'])}</span></div>",
            unsafe_allow_html=True,
        )
        if st.button("Inspect & Edit", key=f"fc_{d['id']}"):
            st.session_state.open_doc = d["id"]
            st.rerun()


# ---------------- PDF CROPPER & STRUCTURAL ANALYZER ----------------
elif page == T["analyzer"]:
    st.subheader("🔬 PDF / Image Cropper & Structural Document Analyzer")
    st.caption("Crop any section of a scanned PDF or image, extract text from that exact cropped region, and inspect structural metrics.")

    src_mode = st.radio("Select Source", ["Upload File to Crop & Analyze", "Pick Existing Hub Document"], horizontal=True)
    target_img = None
    full_doc_text = ""

    if src_mode == "Upload File to Crop & Analyze":
        up_an = st.file_uploader("Upload PDF or Image", type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "webp"], key="an_up")
        if up_an:
            tmp_p = UPLOAD_DIR / f"tmp_{secrets.token_hex(3)}_{up_an.name}"
            tmp_p.write_bytes(up_an.getvalue())
            if tmp_p.suffix.lower() == ".pdf":
                pdf = pymupdf.open(str(tmp_p))
                pg_num = st.number_input("Page Number", min_value=1, max_value=len(pdf), value=1)
                pix = pdf[pg_num - 1].get_pixmap(dpi=180)
                target_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                full_doc_text = "\n".join(p.get_text("text") for p in pdf)
                pdf.close()
            else:
                target_img = Image.open(tmp_p).convert("RGB")
            if not full_doc_text.strip() and target_img is not None:
                full_doc_text = pytesseract.image_to_string(target_img.convert("L"), lang="eng")
    else:
        docs_avail = query_docs()
        if docs_avail:
            sel_d = st.selectbox("Choose Document", docs_avail, format_func=lambda d: f"#{d['id']} — {d['title']}")
            full_doc_text = sel_d["raw_text"]
            conn = get_conn()
            vrow = conn.execute("SELECT file_path FROM versions WHERE doc_id=? ORDER BY version_num DESC LIMIT 1", (sel_d["id"],)).fetchone()
            conn.close()
            if vrow and vrow["file_path"] and os.path.exists(vrow["file_path"]):
                p = Path(vrow["file_path"])
                if p.suffix.lower() == ".pdf":
                    pdf = pymupdf.open(str(p))
                    pix = pdf[0].get_pixmap(dpi=180)
                    target_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    pdf.close()
                else:
                    target_img = Image.open(p).convert("RGB")
            else:
                target_img = Image.new("RGB", (800, 420), color=(248, 250, 252))

    if target_img is not None:
        col_crop, col_res = st.columns([1.1, 0.9], gap="large")
        with col_crop:
            st.markdown("#### ✂️ Region Cropper")
            cc1, cc2 = st.columns(2)
            left_pct = cc1.slider("Left %", 0, 90, 0)
            right_pct = cc2.slider("Right %", 10, 100, 100)
            top_pct = cc1.slider("Top %", 0, 90, 0)
            bottom_pct = cc2.slider("Bottom %", 10, 100, 100)

            w, h = target_img.size
            x1, y1 = int(w * min(left_pct, right_pct - 5) / 100), int(h * min(top_pct, bottom_pct - 5) / 100)
            x2, y2 = int(w * max(right_pct, left_pct + 5) / 100), int(h * max(bottom_pct, top_pct + 5) / 100)
            cropped = target_img.crop((x1, y1, x2, y2))

            st.image(cropped, caption=f"Cropped Selection ({x2-x1}×{y2-y1} px)", use_container_width=True)
            buf = io.BytesIO()
            cropped.save(buf, format="PNG")
            st.download_button("⬇️ Download Cropped PNG", buf.getvalue(), file_name="mnnit_cropped.png", mime="image/png")

        with col_res:
            st.markdown("#### 🔍 Cropped OCR & Document Analyzer")
            if st.button("Run OCR on Cropped Box", type="primary"):
                crop_txt = pytesseract.image_to_string(cropped.convert("L"), lang="eng").strip()
                st.text_area("Extracted Text from Crop", crop_txt or "(No text detected in selected region)", height=130)

            stats = analyze_document_structure(full_doc_text)
            m1, m2, m3 = st.columns(3)
            m1.metric("Words", stats["word_count"])
            m2.metric("Lines", stats["line_count"])
            m3.metric("Lexical Richness", f"{stats['lexical_richness_pct']}%")

            st.write("**Reference Codes:**", ", ".join(stats["ids"]) or "None")
            st.write("**Roll Numbers:**", ", ".join(stats["rolls"]) or "None")
            st.write("**Dates & Amounts:**", ", ".join(stats["dates"] + stats["amounts"]) or "None")

            if stats["top_terms"]:
                st.markdown("**Top Keywords:**")
                st.bar_chart(pd.Series(stats["top_terms"]))


# ---------------- INTERACTIVE DRAG & DROP KNOWLEDGE WEB ----------------
elif page == T["web"]:
    st.subheader("🕸️ Interactive Drag-and-Drop Knowledge Web")
    st.caption("Select a layout pattern and drag any node on the canvas to rearrange connections.")

    g1, g2 = st.columns([1.4, 1.6])
    layout_mode = g1.selectbox(
        "Graph Layout Pattern",
        [
            "Cyclic / Orbital Ring",
            "Hierarchical Tree (Top-Down)",
            "Branched Mind-Map (Radial Hub)",
            "Bipartite Role Matrix",
            "Force-Directed Cluster",
        ],
    )
    physics_on = g2.toggle("🧲 Enable Spring Physics while Dragging", value=True)

    docs = query_docs()
    dmap = {d["id"]: d for d in docs}
    conn = get_conn()
    all_links = [dict(r) for r in conn.execute("SELECT * FROM links").fetchall()]
    conn.close()
    vlinks = [l for l in all_links if l["src_id"] in dmap and l["tgt_id"] in dmap]

    W, H = 960, 480
    n = max(1, len(docs))
    nodes_payload = []
    group_colors = {"Faculty": "#38bdf8", "Department": "#34d399", "Students": "#fbbf24"}

    for i, d in enumerate(docs):
        if layout_mode == "Cyclic / Orbital Ring":
            ang = 2 * math.pi * i / n - math.pi / 2
            x, y = W / 2 + 195 * math.cos(ang), H / 2 + 150 * math.sin(ang)
        elif layout_mode == "Hierarchical Tree (Top-Down)":
            lvl = {"Department": 0, "Faculty": 1, "Students": 2}.get(d["doc_group"], 1)
            same_lvl = [x_d for x_d in docs if x_d["doc_group"] == d["doc_group"]]
            idx_l = same_lvl.index(d)
            x = (W / (len(same_lvl) + 1)) * (idx_l + 1)
            y = 85 + lvl * 145
        elif layout_mode == "Branched Mind-Map (Radial Hub)":
            if i == 0:
                x, y = W / 2, H / 2
            else:
                ang = 2 * math.pi * (i - 1) / max(1, n - 1)
                branch = 145 if i % 2 == 0 else 220
                x, y = W / 2 + branch * 1.45 * math.cos(ang), H / 2 + branch * 0.85 * math.sin(ang)
        elif layout_mode == "Bipartite Role Matrix":
            col_i = i % 3
            row_i = i // 3
            x = 180 + col_i * 300
            y = 105 + row_i * 145
        else:
            cx = {"Department": 240, "Faculty": 700, "Students": 480}.get(d["doc_group"], 480)
            cy = {"Department": 160, "Faculty": 170, "Students": 335}.get(d["doc_group"], 240)
            x = cx + 85 * math.cos(i * 2.1)
            y = cy + 70 * math.sin(i * 2.1)

        short_title = d["title"].split("—")[0].strip() if "—" in d["title"] else d["title"][:16]
        nodes_payload.append({
            "id": d["id"],
            "label": f"#{d['id']} {short_title}",
            "sub": d["category"][:22],
            "color": group_colors.get(d["doc_group"], "#cbd5e1"),
            "x": round(x, 1),
            "y": round(y, 1),
        })

    edges_payload = [{"src": l["src_id"], "tgt": l["tgt_id"], "label": l["relation"]} for l in vlinks]

    canvas_html = (
        f"<div style='background:linear-gradient(145deg,{PAL['primary']},#09152b);border:2px solid {PAL['accent']};border-radius:14px;padding:10px;'>"
        f"<div style='display:flex;justify-content:space-between;color:#f8fafc;font-family:sans-serif;font-size:12px;padding:0 6px 8px 6px;'>"
        f"<span>🖱️ <b>Drag any node</b> to rearrange • Pattern: <b>{esc(layout_mode)}</b></span>"
        f"<span>🔵 Faculty &nbsp; 🟢 Department &nbsp; 🟡 Students</span>"
        f"</div>"
        f"<canvas id='kweb' width='{W}' height='{H}' style='width:100%;height:450px;cursor:grab;display:block;border-radius:10px;background:rgba(8,20,44,0.72);'></canvas>"
        f"</div>"
        f"<script>"
        f"const nodes = {json.dumps(nodes_payload)};"
        f"const edges = {json.dumps(edges_payload)};"
        f"const physics = {str(physics_on).lower()};"
        f"const accent = '{PAL['accent']}';"
        f"const canvas = document.getElementById('kweb');"
        f"const ctx = canvas.getContext('2d');"
        f"let dragging = null;"
        f"function getNode(id) {{ return nodes.find(n => n.id === id); }}"
        f"function drawPill(text, x, y, bg, fg, font) {{"
        f"  ctx.font = font;"
        f"  const w = ctx.measureText(text).width + 12;"
        f"  ctx.fillStyle = bg;"
        f"  ctx.beginPath(); ctx.roundRect(x - w/2, y - 10, w, 18, 6); ctx.fill();"
        f"  ctx.fillStyle = fg; ctx.textAlign = 'center'; ctx.fillText(text, x, y + 3);"
        f"}}"
        f"function draw() {{"
        f"  ctx.clearRect(0, 0, canvas.width, canvas.height);"
        f"  edges.forEach(e => {{"
        f"    const a = getNode(e.src), b = getNode(e.tgt);"
        f"    if (!a || !b) return;"
        f"    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y);"
        f"    ctx.strokeStyle = accent; ctx.lineWidth = 2.2; ctx.stroke();"
        f"    drawPill(e.label, (a.x + b.x)/2, (a.y + b.y)/2, 'rgba(8,28,54,0.9)', '#fef08a', 'bold 10px sans-serif');"
        f"  }});"
        f"  nodes.forEach(n => {{"
        f"    ctx.beginPath(); ctx.arc(n.x, n.y, 20, 0, Math.PI * 2);"
        f"    ctx.fillStyle = n.color; ctx.fill();"
        f"    ctx.lineWidth = 2.5; ctx.strokeStyle = '#ffffff'; ctx.stroke();"
        f"    ctx.fillStyle = '#081c36'; ctx.font = 'bold 11px sans-serif'; ctx.textAlign = 'center';"
        f"    ctx.fillText('#' + n.id, n.x, n.y + 4);"
        f"    drawPill(n.label, n.x, n.y + 33, 'rgba(15,23,42,0.88)', '#ffffff', 'bold 11px sans-serif');"
        f"  }});"
        f"}}"
        f"function getPos(evt) {{"
        f"  const r = canvas.getBoundingClientRect();"
        f"  return {{ x: (evt.clientX - r.left) * (canvas.width / r.width), y: (evt.clientY - r.top) * (canvas.height / r.height) }};"
        f"}}"
        f"canvas.addEventListener('mousedown', e => {{ const p = getPos(e); dragging = nodes.find(n => Math.hypot(n.x - p.x, n.y - p.y) <= 26) || null; if (dragging) canvas.style.cursor = 'grabbing'; }});"
        f"canvas.addEventListener('mousemove', e => {{"
        f"  if (!dragging) return;"
        f"  const p = getPos(e);"
        f"  dragging.x = Math.max(45, Math.min(canvas.width - 45, p.x));"
        f"  dragging.y = Math.max(35, Math.min(canvas.height - 50, p.y));"
        f"  if (physics) {{"
        f"    edges.forEach(ed => {{"
        f"      let other = ed.src === dragging.id ? getNode(ed.tgt) : (ed.tgt === dragging.id ? getNode(ed.src) : null);"
        f"      if (other) {{ other.x += (dragging.x - other.x) * 0.04; other.y += (dragging.y - other.y) * 0.04; }}"
        f"    }});"
        f"  }}"
        f"  draw();"
        f"}});"
        f"window.addEventListener('mouseup', () => {{ dragging = null; canvas.style.cursor = 'grab'; }});"
        f"draw();"
        f"</script>"
    )
    components.html(canvas_html, height=505)

    if role in {"admin", "faculty", "staff"} and len(docs) >= 2:
        with st.expander("➕ Connect Two Records"):
            lc1, lc2, lc3 = st.columns([2, 2, 1.5])
            s_id = lc1.selectbox("Source", list(dmap.keys()), format_func=lambda i: f"#{i} — {dmap[i]['title']}")
            t_id = lc2.selectbox("Target", [i for i in dmap.keys() if i != s_id], format_func=lambda i: f"#{i} — {dmap[i]['title']}")
            rel = lc3.text_input("Relationship", "Funded Output")
            if st.button("Link Records"):
                conn = get_conn()
                conn.execute("INSERT INTO links (src_id, tgt_id, relation) VALUES (?,?,?)", (s_id, t_id, rel))
                conn.commit()
                conn.close()
                log_audit(user["email"], role, "RECORD_LINKED", s_id, f"Doc #{t_id}", details=rel)
                st.rerun()


# ---------------- DOCUMENT HUB & SEARCH ----------------
elif page == T["hub"]:
    f1, f2, f3, f4 = st.columns([2.2, 1, 1.2, 0.9])
    q = f1.text_input(T["search_ph"])
    grp_opts = ["ALL"] + (["Students"] if role == "student" else list(CATEGORY_GROUPS.keys()))
    grp = f2.selectbox("Group", grp_opts)
    cat_opts = ["ALL"] + (sorted(STUDENT_ALLOWED) if role == "student" else ALL_CATEGORIES)
    cat = f3.selectbox("Category", cat_opts)
    st_opts = ["ACTIVE"] if role in {"student", "viewer"} else ["ACTIVE", "NEEDS_REVIEW", "ARCHIVED", "ALL"]
    status = f4.selectbox("Status", st_opts)

    docs = query_docs(q, grp, cat, status)
    if docs:
        st.download_button("⬇️ Export CSV", pd.DataFrame(docs).to_csv(index=False).encode(), "mnnit_docs.csv", "text/csv")

    for d in docs:
        c1, c2, c3 = st.columns([3.3, 1.4, 0.7])
        c1.markdown(
            f"<div class='hub-card'><b>{esc(d['title'])}</b> &nbsp; <code>{esc(d['filename'])}</code><br>"
            f"<span class='muted'>{highlight_snippet(d['raw_text'], q)}</span></div>",
            unsafe_allow_html=True,
        )
        c2.markdown(
            f"**{d['doc_group']}** / {d['category']}<br>"
            f"<span class='muted'>Date: `{d['doc_date'] or '—'}` • v{d['current_version']} • Conf: `{d['confidence']}`</span>",
            unsafe_allow_html=True,
        )
        if d["needs_review"]:
            c2.warning("Needs Review")
        if c3.button("Open", key=f"hub_o_{d['id']}", use_container_width=True):
            st.session_state.open_doc = d["id"]
            st.rerun()


# ---------------- BATCH SCAN UPLOAD ----------------
elif page == T["upload"]:
    st.subheader("📤 Batch Scan Upload & Ensemble ML Classification")
    ups = st.file_uploader("Drop scanned PDFs or Images (PNG, JPG, TIFF, WEBP)", type=["pdf", "png", "jpg", "jpeg", "tif", "tiff", "webp"], accept_multiple_files=True)
    if ups and st.button("🚀 Run OCR & Auto-Classify", type="primary"):
        conn = get_conn()
        for f in ups:
            raw = f.getvalue()
            fhash = hashlib.sha256(raw).hexdigest()
            dup = conn.execute("SELECT doc_id, file_name FROM versions WHERE file_hash=?", (fhash,)).fetchone()
            if dup:
                st.warning(f"⚠️ Duplicate skipped: **{f.name}** matches Document #{dup['doc_id']}.")
                continue

            dest = UPLOAD_DIR / f"{secrets.token_hex(4)}_{f.name}"
            dest.write_bytes(raw)
            with st.spinner(f"Reading {f.name}..."):
                res = predict_document(str(dest))

            ts = now_utc()
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO documents (title, filename, doc_group, category, doc_date, names, roll_id, grant_amt, ref_no, raw_text, confidence, needs_review, is_archived, uploader, current_version, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,?,1,?)",
                (res["title"], f.name, res["doc_group"], res["category"], res["doc_date"], res["names"], res["roll_id"], res["grant_amt"], res["ref_no"], res["raw_text"], res["confidence"], res["needs_review"], user["email"], ts),
            )
            nid = cur.lastrowid
            cur.execute("INSERT INTO versions (doc_id, version_num, file_name, file_path, file_hash, uploaded_by, note, created_at) VALUES (?,1,?,?,?,?,?,?)",
                        (nid, f.name, str(dest), fhash, user["email"], "Batch OCR + ML upload (v1)", ts))

            if res["all_ids"]:
                others = cur.execute("SELECT id, ref_no, raw_text FROM documents WHERE id != ?", (nid,)).fetchall()
                for oth in others:
                    hay = f"{oth['ref_no']} {oth['raw_text']}".upper()
                    shared = [c for c in res["all_ids"] if c in hay and not c.startswith("DOC-")]
                    if shared:
                        cur.execute("INSERT INTO links (src_id, tgt_id, relation) VALUES (?,?,?)", (nid, oth["id"], f"Shared ID ({', '.join(shared[:2])})"))

            conn.commit()
            log_audit(user["email"], role, "DOCUMENT_UPLOADED", nid, f.name, details=f"{res['doc_group']} / {res['category']} (conf={res['confidence']})")
            st.success(f"✅ **{f.name}** → **{res['doc_group']} / {res['category']}** (Confidence: `{res['confidence']}`)")
        conn.close()


# ---------------- GOVERNANCE & AUDIT VAULT ----------------
elif page == T["admin_desk"]:
    st.subheader("🛡️ Governance & Immutable Audit Vault")
    conn = get_conn()
    logs = [dict(r) for r in conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()]
    conn.close()
    if logs:
        df_l = pd.DataFrame(logs)
        st.download_button("⬇️ Export Audit CSV", df_l.to_csv(index=False).encode(), "mnnit_audit.csv", "text/csv")
        st.dataframe(df_l, use_container_width=True)
