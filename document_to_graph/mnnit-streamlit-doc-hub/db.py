import sqlite3
import hashlib
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "mnnit_doc_hub.db"


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE IF NOT EXISTS directory_entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        role TEXT NOT NULL,
        full_name TEXT NOT NULL,
        department TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS viewer_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        organization TEXT DEFAULT 'External',
        purpose TEXT NOT NULL,
        status TEXT DEFAULT 'PENDING',
        reviewed_by TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        original_filename TEXT NOT NULL,
        department TEXT NOT NULL,
        doc_group TEXT NOT NULL,
        category TEXT NOT NULL,
        document_date TEXT DEFAULT '',
        extracted_names TEXT DEFAULT '',
        roll_id TEXT DEFAULT '',
        grant_amount TEXT DEFAULT '',
        reference_no TEXT DEFAULT '',
        extracted_text TEXT DEFAULT '',
        ml_status TEXT DEFAULT 'CLASSIFIED',
        confidence REAL DEFAULT 0.0,
        needs_review INTEGER DEFAULT 0,
        is_archived INTEGER DEFAULT 0,
        uploader_email TEXT NOT NULL,
        current_version INTEGER DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS document_versions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        version_number INTEGER NOT NULL,
        file_name TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        file_hash TEXT NOT NULL,
        file_size_kb REAL DEFAULT 0,
        mime_type TEXT DEFAULT 'application/pdf',
        uploaded_by TEXT NOT NULL,
        change_note TEXT DEFAULT 'Initial upload',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS document_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        target_doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        relation_label TEXT DEFAULT 'Related Record',
        created_by TEXT NOT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        actor_email TEXT NOT NULL,
        actor_role TEXT NOT NULL,
        action TEXT NOT NULL,
        document_id INTEGER,
        target TEXT DEFAULT '',
        field_name TEXT DEFAULT '',
        old_value TEXT DEFAULT '',
        new_value TEXT DEFAULT '',
        details TEXT DEFAULT '',
        created_at TEXT NOT NULL
    );
    """)

    seed_dir = [
        ("director@mnnit.ac.in", "admin", "Director, MNNIT Allahabad", "Central Administration"),
        ("academics@mnnit.ac.in", "admin", "Dean (Academics)", "Central Administration"),
        ("osd@mnnit.ac.in", "admin", "Officer on Special Duty (OSD)", "Central Administration"),
        ("deanrc@mnnit.ac.in", "admin", "Dean (Research & Consultancy)", "Central Administration"),
        ("hcsed@mnnit.ac.in", "faculty", "Head, Computer Science & Engineering", "Computer Science & Engineering"),
        ("hmed@mnnit.ac.in", "faculty", "Head, Mechanical Engineering", "Mechanical Engineering"),
        ("heed@mnnit.ac.in", "faculty", "Head, Electrical Engineering", "Electrical Engineering"),
        ("helexd@mnnit.ac.in", "faculty", "Head, Electronics & Communication Engg.", "Electronics & Communication Engineering"),
        ("divyak@mnnit.ac.in", "faculty", "F.I., Examination", "Computer Science & Engineering"),
        ("dracad@mnnit.ac.in", "staff", "Deputy Registrar (Academic & SW)", "Central Administration"),
        ("arrc@mnnit.ac.in", "staff", "Office of Dean R&C Staff", "Central Administration"),
        ("manas@mnnit.ac.in", "staff", "Assistant Registrar (Admin - II)", "Central Administration"),
    ]
    for em, rl, fn, dp in seed_dir:
        cur.execute(
            "INSERT OR IGNORE INTO directory_entries (email, role, full_name, department) VALUES (?, ?, ?, ?)",
            (em, rl, fn, dp),
        )

    # Seed 4 interconnected demo documents matching the Hackathon Must-Pass Checklist
    count = cur.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    if count == 0:
        upload_dir = Path(__file__).resolve().parent / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        now = utcnow()

        samples = [
            (
                "DOC-01-04 — Grant Sanction Letters",
                "scan_grant_20250814.svg",
                "Computer Science & Engineering",
                "Department",
                "Grant Sanction Letters",
                "2025-08-14",
                "Nidra Vaidya (FAC-001)",
                "",
                "INR 175,000",
                "DOC-01-04 / GRT-001",
                "Document reference: DOC-01-04
Date: 2025-08-14 (14/08/2025, August 2025)
Faculty: Nidra Vaidya (FAC-001)
Project reference: PRJ-001
Grant reference: GRT-001
Budget: INR 175,000
Recurring grant allocation sanctioned for department research infrastructure.",
                "CLASSIFIED",
                0.976,
                0,
                "dracad@mnnit.ac.in",
                "DEPARTMENT • GRANT SANCTION LETTER",
                ["Document reference: DOC-01-04", "Date: 14/08/2025 (August 2025)", "Faculty: Nidra Vaidya (FAC-001)", "Grant reference: GRT-001 | Project: PRJ-001", "Budget: INR 175,000"],
            ),
            (
                "DOC-01-03 — Patents",
                "scan_patent_104.svg",
                "Computer Science & Engineering",
                "Faculty",
                "Patents",
                "2024-09-01",
                "Nidra Vaidya (FAC-001)",
                "",
                "",
                "DOC-01-03 / SYN-PAT-001",
                "Document reference: DOC-01-03
Date: 2024-09-01
Faculty: Nidra Vaidya (FAC-001)
Project reference: PRJ-001
Application reference: SYN-PAT-001
Patent filing linked to research project PRJ-001 and grant GRT-001.",
                "CLASSIFIED",
                0.955,
                0,
                "hcsed@mnnit.ac.in",
                "FACULTY • PATENT FILING",
                ["Document reference: DOC-01-03", "Date: 2024-09-01", "Faculty: Nidra Vaidya (FAC-001)", "Project: PRJ-001 | Application: SYN-PAT-001"],
            ),
            (
                "DOC-03-14 — B.Tech / M.Tech Project Reports",
                "DOC-03-14.svg",
                "Computer Science & Engineering",
                "Students",
                "B.Tech / M.Tech Project Reports",
                "2023-09-03",
                "Mitesh Nagar (FAC-003); Ayush Bhatia (20263031)",
                "20263031",
                "",
                "DOC-03-14 / PRJ-003",
                "Document reference: DOC-03-14
Date: 2023-09-03
Project reference: PRJ-003
Student: Ayush Bhatia (20263031)
Supervisor: Mitesh Nagar (FAC-003)
BTech Final Project Prototype and Methodology Report.",
                "CLASSIFIED",
                0.991,
                0,
                "dracad@mnnit.ac.in",
                "STUDENTS • B.TECH PROJECT REPORT",
                ["Document reference: DOC-03-14", "Date: 2023-09-03", "Student: Ayush Bhatia (20263031)", "Supervisor: Mitesh Nagar (FAC-003) | PRJ-003"],
            ),
            (
                "DOC-07-15 — UFM / Disciplinary Cases",
                "scan_ufm_002.svg",
                "Central Administration",
                "Students",
                "UFM / Disciplinary Cases",
                "2025-11-21",
                "Exam Disciplinary Committee",
                "20254099",
                "",
                "SYN-UFM-002",
                "Case ID: SYN-UFM-002
Date: 2025-11-21
Student ID: 20254099
Disciplinary UFM standing committee warning notice. Strictly restricted from student accounts.",
                "CLASSIFIED",
                0.987,
                0,
                "divyak@mnnit.ac.in",
                "CONFIDENTIAL • UFM / DISCIPLINARY NOTICE",
                ["Case ID: SYN-UFM-002", "Date: 2025-11-21", "Student ID: 20254099", "RESTRICTED: Exam Cell & Admin Only"],
            ),
        ]

        doc_ids = []
        for (title, fname, dept, grp, cat, ddate, names, roll, grant, refno, txt, ml_st, conf, rev, upl, hdr, lines) in samples:
            svg_path = upload_dir / fname
            body = "".join(
                f'<text x="40" y="{130 + i*34}" font-family="Segoe UI, Arial" font-size="16" fill="#1e293b">{ln}</text>'
                for i, ln in enumerate(lines)
            )
            svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" width="760" height="440" viewBox="0 0 760 440">
  <rect width="760" height="440" fill="#ffffff" stroke="#cbd5e1" stroke-width="2"/>
  <rect x="0" y="0" width="760" height="80" fill="#0f2c59"/>
  <rect x="0" y="80" width="760" height="5" fill="#d4af37"/>
  <text x="40" y="38" font-family="Segoe UI, Arial" font-size="18" font-weight="bold" fill="#ffffff">MNNIT ALLAHABAD — SMART DEPARTMENT DOCUMENT HUB</text>
  <text x="40" y="64" font-family="Segoe UI, Arial" font-size="13" fill="#f3e5ab">{hdr}</text>
  {body}
</svg>"""
            svg_path.write_text(svg_content, encoding="utf-8")
            raw = svg_path.read_bytes()

            cur.execute(
                """INSERT INTO documents
                (title, original_filename, department, doc_group, category, document_date,
                 extracted_names, roll_id, grant_amount, reference_no, extracted_text,
                 ml_status, confidence, needs_review, is_archived, uploader_email, current_version, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 1, ?, ?)""",
                (title, fname, dept, grp, cat, ddate, names, roll, grant, refno, txt, ml_st, conf, rev, upl, now, now),
            )
            did = cur.lastrowid
            doc_ids.append(did)
            cur.execute(
                """INSERT INTO document_versions
                (document_id, version_number, file_name, stored_path, file_hash, file_size_kb, mime_type, uploaded_by, change_note, created_at)
                VALUES (?, 1, ?, ?, ?, ?, 'image/svg+xml', ?, 'Initial seeded scan (v1)', ?)""",
                (did, fname, str(svg_path), hashlib.sha256(raw).hexdigest(), round(len(raw) / 1024, 2), upl, now),
            )

        # Link Grant <-> Patent <-> Student Project in Knowledge Graph
        if len(doc_ids) >= 3:
            cur.execute(
                "INSERT INTO document_links (source_doc_id, target_doc_id, relation_label, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                (doc_ids[0], doc_ids[1], "Funded Patent (PRJ-001)", "hcsed@mnnit.ac.in", now),
            )
            cur.execute(
                "INSERT INTO document_links (source_doc_id, target_doc_id, relation_label, created_by, created_at) VALUES (?, ?, ?, ?, ?)",
                (doc_ids[0], doc_ids[2], "Student Research Output", "hcsed@mnnit.ac.in", now),
            )

    conn.commit()
    conn.close()


def log_audit(actor_email: str, actor_role: str, action: str, document_id=None, target="", field_name="", old_value="", new_value="", details=""):
    conn = get_conn()
    conn.execute(
        """INSERT INTO audit_logs
        (actor_email, actor_role, action, document_id, target, field_name, old_value, new_value, details, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (actor_email, actor_role, action, document_id, target, field_name, str(old_value or ""), str(new_value or ""), details, utcnow()),
    )
    conn.commit()
    conn.close()
