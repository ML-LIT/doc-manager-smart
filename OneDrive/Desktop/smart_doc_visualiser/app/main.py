import base64
import json
import os
import re
import urllib.request
from dataclasses import asdict, dataclass, field
import joblib
import pandas as pd
import pymupdf
import pytesseract
from PIL import Image, ImageOps
from scipy.sparse import hstack

if os.name == "nt":
    win_tesseract = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(win_tesseract):
        pytesseract.pytesseract.tesseract_cmd = win_tesseract

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_BUNDLE_PATH = os.environ.get(
    "DOC_MODEL_PATH", os.path.join(BASE_DIR, "doc_ensemble_model.pkl")
)
IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"]
CONFIDENCE_THRESHOLD = 0.75

CATEGORY_TO_GROUP = {
    "research_papers": "Faculty",
    "patents": "Faculty",
    "faculty_grants": "Faculty",
    "faculty_evaluations": "Faculty",
    "department_grants": "Department",
    "circulars": "Department",
    "official_notices": "Department",
    "meeting_minutes": "Department",
    "lab_allocations": "Department",
    "internships": "Students",
    "scholarships": "Students",
    "projects": "Students",
    "ufm": "Students",
    "student_certificates": "Students",
}


@dataclass
class MLPipelineRequest:
    document_id: str
    file_path: str
    file_name: str
    mime_type: str = ""
    department: str = ""
    ai_vision_api_key: str | None = None


@dataclass
class MLPipelineResult:
    status: str
    doc_group: str
    category: str
    confidence: float
    needs_review: bool
    extracted_text: str
    document_date: str
    extracted_names: str
    roll_id: str
    grant_amount: str
    reference_no: str
    suggested_title: str
    suggested_links: list = field(default_factory=list)


def _normalize_category_name(raw_cat):
    key = str(raw_cat or "").strip().lower().replace(" ", "_").replace("-", "_")
    mapping = {
        "grants": "department_grants",
        "grant": "department_grants",
        "project": "projects",
        "btech_project": "projects",
        "b_tech_project": "projects",
        "internship": "internships",
        "scholarship": "scholarships",
        "patent": "patents",
        "research_paper": "research_papers",
        "paper": "research_papers",
        "circular": "circulars",
        "notice": "official_notices",
        "ufm_case": "ufm",
        "disciplinary": "ufm",
    }
    resolved = mapping.get(key, key)
    return resolved if resolved in CATEGORY_TO_GROUP else "circulars"


def _ocr_pil_image(img):
    gray = ImageOps.autocontrast(ImageOps.grayscale(img))
    data = pytesseract.image_to_data(gray, lang="eng", output_type=pytesseract.Output.DICT)
    words = []
    confs = []
    for tok, conf in zip(data["text"], data["conf"]):
        cleaned = tok.strip()
        if cleaned:
            words.append(cleaned)
        try:
            val = float(conf)
            if val >= 0:
                confs.append(val / 100.0)
        except ValueError:
            pass
    lines = [" ".join(words).strip()] if words else []
    text = "\n".join(lines)
    avg_conf = round(sum(confs) / len(confs), 4) if confs else 0.0
    return text, avg_conf


def _vision_ocr_fallback(file_path, api_key):
    if not api_key:
        return ""
    try:
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".pdf":
            pdf = pymupdf.open(file_path)
            if len(pdf) == 0:
                pdf.close()
                return ""
            pix = pdf[0].get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            pdf.close()
            mime = "image/png"
        else:
            with open(file_path, "rb") as f:
                img_bytes = f.read()
            mime = "image/png" if ext == ".png" else "image/jpeg"

        b64_data = base64.b64encode(img_bytes).decode("utf-8")
        payload = {
            "model": "gpt-4o-mini",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Extract all readable text from this scanned college document accurately."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64_data}"}},
                    ],
                }
            ],
            "temperature": 0,
        }
        req = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"].strip()
    except Exception:
        return ""


def extract_text_offline_and_vision(file_path, ai_vision_api_key=None):
    ext = os.path.splitext(file_path)[1].lower()
    page_texts = []
    confidences = []

    if ext == ".pdf":
        pdf = pymupdf.open(file_path)
        for i in range(len(pdf)):
            page = pdf[i]
            digital_text = page.get_text("text").strip()
            if len(digital_text) >= 35:
                clean_lines = [" ".join(ln.split()) for ln in digital_text.splitlines() if ln.strip()]
                page_texts.append("\n".join(clean_lines))
                confidences.append(0.98)
            else:
                pix = page.get_pixmap(dpi=250)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                ocr_txt, ocr_conf = _ocr_pil_image(img)
                page_texts.append(ocr_txt)
                confidences.append(ocr_conf)
        pdf.close()

    elif ext in IMAGE_EXTS:
        with Image.open(file_path) as img:
            ocr_txt, ocr_conf = _ocr_pil_image(img.copy())
            page_texts.append(ocr_txt)
            confidences.append(ocr_conf)

    else:
        raise ValueError(f"Unsupported file format: {ext}")

    full_text = "\n".join([t for t in page_texts if t]).strip()
    avg_ocr_conf = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

    if ai_vision_api_key and (avg_ocr_conf < 0.65 or len(full_text) < 25):
        vision_text = _vision_ocr_fallback(file_path, ai_vision_api_key)
        if len(vision_text) > len(full_text):
            full_text = vision_text
            avg_ocr_conf = max(avg_ocr_conf, 0.90)

    return full_text, avg_ocr_conf


def _normalize_date_to_iso(text):
    months = {
        "jan": "01", "january": "01",
        "feb": "02", "february": "02",
        "mar": "03", "march": "03",
        "apr": "04", "april": "04",
        "may": "05",
        "jun": "06", "june": "06",
        "jul": "07", "july": "07",
        "aug": "08", "august": "08",
        "sep": "09", "sept": "09", "september": "09",
        "oct": "10", "october": "10",
        "nov": "11", "november": "11",
        "dec": "12", "december": "12",
    }

    m_line = re.search(r"\bDate\s*:\s*([^\n]+)", text, flags=re.IGNORECASE)
    search_pool = (m_line.group(1) + "\n" + text) if m_line else text

    m_iso = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", search_pool)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"

    m_dmy = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", search_pool)
    if m_dmy:
        d, m, y = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        if 1 <= m <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{m:02d}-{d:02d}"

    m_mon = re.search(
        r"\b(\d{1,2})?\s*(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?\s+(\d{4})\b",
        search_pool,
        flags=re.IGNORECASE,
    )
    if m_mon:
        day_part = int(m_mon.group(1)) if m_mon.group(1) else 1
        mon_part = months.get(m_mon.group(2).lower(), "01")
        year_part = int(m_mon.group(3))
        return f"{year_part:04d}-{mon_part}-{day_part:02d}"

    return ""


def extract_structured_fields(text, file_name):
    def grab_line(label_pat):
        m = re.search(r"(?:" + label_pat + r")\s*:\s*([^\n]+)", text, flags=re.IGNORECASE)
        return m.group(1).strip() if m else ""

    doc_date = _normalize_date_to_iso(text)

    roll_id = grab_line(r"Roll\s*(?:No|ID)?|Reg(?:istration)?\s*(?:No|ID)?|Student\s*ID")
    if not roll_id:
        m_std = re.search(r"\b\d{2}[A-Z]{2,5}\d{2,4}\b", text.upper())
        m_syn = re.search(r"\bSYN-(?:BT|CASE-STU)-[A-Z0-9-]+\b", text.upper())
        if m_std:
            roll_id = m_std.group(0)
        elif m_syn:
            roll_id = m_syn.group(0)
        else:
            m_stu_paren = re.search(r"\bStudent\s*:\s*[^(\n]+\(([^)\n]+)\)", text, flags=re.IGNORECASE)
            if m_stu_paren:
                roll_id = m_stu_paren.group(1).strip()

    grant_amount = grab_line(r"Amount|Budget|Grant\s*Amount|Sanction\s*Amount")
    if not grant_amount:
        m_amt = re.search(
            r"\b(?:INR|Rs\.?|₹)\s?\d[\d,]*(?:\.\d{1,2})?(?:\s?(?:lakh|lakhs|crore|crores))?\b",
            text,
            flags=re.IGNORECASE,
        )
        if m_amt:
            grant_amount = re.sub(r"\s+", " ", m_amt.group(0)).strip()

    ref_no = grab_line(
        r"Document\s*reference|Grant\s*reference|Project\s*reference|Allocation\s*ID|Case\s*ID|Reference\s*(?:No|Number)?"
    )
    if not ref_no:
        m_code = re.search(r"\b(?:DOC|PRJ|GRT|REC|SYN-UFM)-[A-Z0-9-]+\b", text.upper())
        if m_code:
            ref_no = m_code.group(0)

    names_found = []
    for label in [r"Student", r"Supervisor", r"Faculty", r"Principal\s*Investigator", r"Name"]:
        val = grab_line(label)
        if val:
            clean_val = re.sub(r"\([^)]*\)", "", val).strip()
            if clean_val and clean_val not in names_found:
                names_found.append(clean_val)

    if not names_found:
        caps_names = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z]\.?){0,2}\s+[A-Z][a-z]+\b", text)
        ignore_phrases = {"Meridian Institute", "Mechanical Engineering", "Computer Science", "Fictional Data"}
        for nm in caps_names:
            if nm not in ignore_phrases and nm not in names_found:
                names_found.append(nm)
            if len(names_found) >= 3:
                break

    extracted_names = ", ".join(names_found)

    title_candidate = ""
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()]:
        low = line.lower()
        if "synthetic sample" in low or "meridian institute" in low or "fictional data" in low:
            continue
        if ":" not in line and 12 <= len(line) <= 95:
            title_candidate = line
            break

    if not title_candidate:
        base_clean = re.sub(r"^(?:scan_|img_)\d+", "", os.path.splitext(file_name)[0], flags=re.IGNORECASE)
        base_clean = base_clean.replace("_", " ").replace("-", " ").strip()
        title_candidate = base_clean.title() if base_clean else "Department Document"

    return {
        "document_date": doc_date,
        "extracted_names": extracted_names,
        "roll_id": roll_id,
        "grant_amount": grant_amount,
        "reference_no": ref_no,
        "suggested_title": title_candidate,
    }


def _classify_document(text, fields, avg_ocr_conf):
    meta_row = {
        "word_count": len(text.split()),
        "has_project_ref": 1 if re.search(r"\bPRJ-[A-Z0-9-]+\b", text.upper()) else 0,
        "has_grant_ref": 1 if re.search(r"\b(?:GRT|REC)-[A-Z0-9-]+\b", text.upper()) or fields["grant_amount"] else 0,
        "has_case_id": 1 if re.search(r"\b(?:SYN-UFM|UFM)-[A-Z0-9-]+\b", text.upper()) else 0,
        "has_student": 1 if fields["roll_id"] or re.search(r"\bstudent\b", text, re.I) else 0,
        "has_faculty": 1 if re.search(r"\b(?:FAC-|supervisor|faculty)\b", text, re.I) else 0,
        "has_amount": 1 if fields["grant_amount"] else 0,
        "kw_project": len(re.findall(r"\b(btech|project|prototype|methodology|supervisor)\b", text, re.I)),
        "kw_grant": len(re.findall(r"\b(grant|allocation|financial year|expenditure|budget)\b", text, re.I)),
        "kw_ufm": len(re.findall(r"\b(disciplinary|ufm|unauthorized|invigilator|committee|warning)\b", text, re.I)),
    }

    if os.path.exists(MODEL_BUNDLE_PATH):
        bundle = joblib.load(MODEL_BUNDLE_PATH)
        vectorizer = bundle["vectorizer"]
        model = bundle["model"]
        meta_cols = bundle["meta_cols"]

        text_vec = vectorizer.transform([text])
        meta_df = pd.DataFrame([meta_row])[meta_cols]
        X = hstack([text_vec, meta_df.values]).tocsr()

        raw_pred = model.predict(X)[0]
        probs = model.predict_proba(X)[0]
        model_conf = float(probs.max())

        low_t = text.lower()
        if "disciplinary" in low_t or "ufm" in low_t or meta_row["has_case_id"]:
            category = "ufm"
        elif "research project proposal" in low_t:
            category = "faculty_grants"
        elif "recurring grant" in low_t or "allocation id" in low_t:
            category = "lab_allocations"
        elif "patent" in low_t:
            category = "patents"
        elif "internship" in low_t:
            category = "internships"
        elif "scholarship" in low_t:
            category = "scholarships"
        else:
            category = _normalize_category_name(raw_pred)

        combined_conf = round(min(model_conf, max(avg_ocr_conf, 0.5)), 3)
        return category, CATEGORY_TO_GROUP[category], combined_conf

    low_t = text.lower()
    if "disciplinary" in low_t or "ufm" in low_t:
        category = "ufm"
    elif "research project proposal" in low_t:
        category = "faculty_grants"
    elif "recurring grant" in low_t or "allocation id" in low_t:
        category = "lab_allocations"
    elif "grant" in low_t or fields["grant_amount"]:
        category = "department_grants"
    elif "patent" in low_t:
        category = "patents"
    elif "internship" in low_t:
        category = "internships"
    elif "scholarship" in low_t:
        category = "scholarships"
    elif "project" in low_t or fields["roll_id"]:
        category = "projects"
    else:
        category = "circulars"

    conf = round(max(0.55, min(0.95, avg_ocr_conf if avg_ocr_conf > 0 else 0.78)), 3)
    return category, CATEGORY_TO_GROUP[category], conf


def suggest_links(result_dict, existing_records=None):
    if not existing_records:
        return []

    tokens = set()
    for field_name in ["roll_id", "reference_no"]:
        val = str(result_dict.get(field_name) or "").strip().upper()
        if val:
            tokens.add(val)

    for code in re.findall(r"\b(?:PRJ|GRT|REC|FAC|SYN)-[A-Z0-9-]+\b", str(result_dict.get("extracted_text") or "").upper()):
        tokens.add(code)

    links = []
    for rec in existing_records:
        rec_blob = json.dumps(rec).upper()
        matched = sorted([t for t in tokens if t in rec_blob])
        if matched:
            links.append({
                "target_document_id": rec.get("id") or rec.get("document_id"),
                "target_file_name": rec.get("file_name", ""),
                "matched_keys": matched,
            })
    return links


def run_local_model(req, existing_records=None):
    if isinstance(req, dict):
        req = MLPipelineRequest(**req)

    try:
        extracted_text, avg_ocr_conf = extract_text_offline_and_vision(
            req.file_path,
            ai_vision_api_key=req.ai_vision_api_key,
        )
        fields = extract_structured_fields(extracted_text, req.file_name)
        category, doc_group, confidence = _classify_document(extracted_text, fields, avg_ocr_conf)

        needs_review = bool(confidence < CONFIDENCE_THRESHOLD or len(extracted_text.strip()) < 20)
        status = "NEEDS_REVIEW" if needs_review else "CLASSIFIED"

        res_obj = MLPipelineResult(
            status=status,
            doc_group=doc_group,
            category=category,
            confidence=confidence,
            needs_review=needs_review,
            extracted_text=extracted_text,
            document_date=fields["document_date"],
            extracted_names=fields["extracted_names"],
            roll_id=fields["roll_id"],
            grant_amount=fields["grant_amount"],
            reference_no=fields["reference_no"],
            suggested_title=fields["suggested_title"],
        )
        res_dict = asdict(res_obj)
        res_dict["suggested_links"] = suggest_links(res_dict, existing_records=existing_records)
        return res_dict

    except Exception as exc:
        err_obj = MLPipelineResult(
            status="ERROR",
            doc_group="Department",
            category="circulars",
            confidence=0.0,
            needs_review=True,
            extracted_text=f"Pipeline error: {exc}",
            document_date="",
            extracted_names="",
            roll_id="",
            grant_amount="",
            reference_no="",
            suggested_title=req.file_name,
            suggested_links=[],
        )
        return asdict(err_obj)