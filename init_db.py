"""
Database Initialization Utility for ClubOps.
Supports initializing either:
  - SQLite demo database (default fallback or `--backend sqlite`)
  - MySQL Server database (`--backend mysql`), executing schema.sql + seed.sql
"""

import argparse
import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


SQLITE_SCHEMA = """
PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_member_workload;
DROP VIEW IF EXISTS v_domain_progress;
DROP VIEW IF EXISTS v_duty_board;

DROP TABLE IF EXISTS DUTY_AUDIT_LOG;
DROP TABLE IF EXISTS DUTY_ASSIGNMENT;
DROP TABLE IF EXISTS DUTY;
DROP TABLE IF EXISTS EVENT;
DROP TABLE IF EXISTS CLUB_ROLE;
DROP TABLE IF EXISTS DOMAIN;
DROP TABLE IF EXISTS USER;
DROP TABLE IF EXISTS CLUB;

CREATE TABLE CLUB (
    club_id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_name TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE DOMAIN (
    domain_id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id INTEGER NOT NULL,
    domain_name TEXT NOT NULL,
    description TEXT,
    UNIQUE (club_id, domain_name),
    FOREIGN KEY (club_id) REFERENCES CLUB(club_id) ON DELETE CASCADE
);

CREATE TABLE USER (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE CLUB_ROLE (
    role_id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    club_id INTEGER NOT NULL,
    domain_id INTEGER NULL,
    role TEXT NOT NULL DEFAULT 'Member'
        CHECK (role IN ('President', 'Vice President', 'Domain Head', 'Member')),
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, club_id),
    FOREIGN KEY (user_id) REFERENCES USER(user_id) ON DELETE CASCADE,
    FOREIGN KEY (club_id) REFERENCES CLUB(club_id) ON DELETE CASCADE,
    FOREIGN KEY (domain_id) REFERENCES DOMAIN(domain_id) ON DELETE SET NULL
);

CREATE TABLE EVENT (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    club_id INTEGER NOT NULL,
    event_name TEXT NOT NULL,
    event_date TEXT NOT NULL,
    venue TEXT,
    status TEXT NOT NULL DEFAULT 'Upcoming'
        CHECK (status IN ('Upcoming', 'Ongoing', 'Completed', 'Cancelled')),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (club_id) REFERENCES CLUB(club_id) ON DELETE CASCADE
);

CREATE TABLE DUTY (
    duty_id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id INTEGER NOT NULL,
    domain_id INTEGER NOT NULL,
    duty_title TEXT NOT NULL,
    description TEXT,
    priority TEXT NOT NULL DEFAULT 'Medium'
        CHECK (priority IN ('Low', 'Medium', 'High', 'Critical')),
    due_date TEXT NULL,
    created_by INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (event_id) REFERENCES EVENT(event_id) ON DELETE CASCADE,
    FOREIGN KEY (domain_id) REFERENCES DOMAIN(domain_id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES USER(user_id) ON DELETE SET NULL
);

CREATE TABLE DUTY_ASSIGNMENT (
    assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    duty_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending'
        CHECK (status IN ('Pending', 'In Progress', 'Completed', 'Blocked')),
    notes TEXT,
    updated_by INTEGER NULL,
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_updated TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (duty_id, user_id),
    FOREIGN KEY (duty_id) REFERENCES DUTY(duty_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES USER(user_id) ON DELETE CASCADE,
    FOREIGN KEY (updated_by) REFERENCES USER(user_id) ON DELETE SET NULL
);

CREATE TABLE DUTY_AUDIT_LOG (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_id INTEGER NOT NULL,
    old_status TEXT NULL,
    new_status TEXT NOT NULL,
    changed_by INTEGER NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (assignment_id) REFERENCES DUTY_ASSIGNMENT(assignment_id) ON DELETE CASCADE,
    FOREIGN KEY (changed_by) REFERENCES USER(user_id) ON DELETE SET NULL
);

CREATE INDEX idx_event_club ON EVENT(club_id, event_date);
CREATE INDEX idx_duty_event_domain ON DUTY(event_id, domain_id);
CREATE INDEX idx_duty_due_date ON DUTY(due_date);
CREATE INDEX idx_assignment_status ON DUTY_ASSIGNMENT(status);
CREATE INDEX idx_assignment_user ON DUTY_ASSIGNMENT(user_id);
CREATE INDEX idx_audit_assignment ON DUTY_AUDIT_LOG(assignment_id, changed_at);

CREATE TRIGGER trg_duty_status_insert
AFTER INSERT ON DUTY_ASSIGNMENT
FOR EACH ROW
BEGIN
    INSERT INTO DUTY_AUDIT_LOG (assignment_id, old_status, new_status, changed_by)
    VALUES (NEW.assignment_id, NULL, NEW.status, NEW.updated_by);
END;

CREATE TRIGGER trg_duty_status_update
AFTER UPDATE OF status ON DUTY_ASSIGNMENT
FOR EACH ROW
WHEN OLD.status <> NEW.status
BEGIN
    INSERT INTO DUTY_AUDIT_LOG (assignment_id, old_status, new_status, changed_by)
    VALUES (NEW.assignment_id, OLD.status, NEW.status, NEW.updated_by);
END;

CREATE VIEW v_duty_board AS
SELECT
    da.assignment_id,
    da.duty_id,
    da.user_id,
    u.name AS user_name,
    u.email AS user_email,
    d.duty_title,
    d.description AS duty_description,
    d.priority,
    d.due_date,
    da.status,
    da.notes,
    da.assigned_at,
    da.last_updated,
    e.event_id,
    e.event_name,
    e.event_date,
    c.club_id,
    c.club_name,
    dom.domain_id,
    dom.domain_name
FROM DUTY_ASSIGNMENT da
JOIN USER u ON da.user_id = u.user_id
JOIN DUTY d ON da.duty_id = d.duty_id
JOIN EVENT e ON d.event_id = e.event_id
JOIN CLUB c ON e.club_id = c.club_id
JOIN DOMAIN dom ON d.domain_id = dom.domain_id;

CREATE VIEW v_domain_progress AS
SELECT
    dom.domain_id,
    dom.club_id,
    dom.domain_name,
    COUNT(da.assignment_id) AS total_duties,
    SUM(CASE WHEN da.status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    SUM(CASE WHEN da.status = 'In Progress' THEN 1 ELSE 0 END) AS in_progress_count,
    SUM(CASE WHEN da.status = 'Completed' THEN 1 ELSE 0 END) AS completed_count,
    SUM(CASE WHEN da.status = 'Blocked' THEN 1 ELSE 0 END) AS blocked_count,
    ROUND(
        COALESCE(SUM(CASE WHEN da.status = 'Completed' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(da.assignment_id), 0), 0),
        1
    ) AS completion_rate
FROM DOMAIN dom
LEFT JOIN DUTY d ON dom.domain_id = d.domain_id
LEFT JOIN DUTY_ASSIGNMENT da ON d.duty_id = da.duty_id
GROUP BY dom.domain_id, dom.club_id, dom.domain_name;

CREATE VIEW v_member_workload AS
SELECT
    u.user_id,
    u.name AS user_name,
    u.email,
    cr.club_id,
    cr.role,
    dom.domain_name,
    COUNT(da.assignment_id) AS total_assigned,
    SUM(CASE WHEN da.status IN ('Pending', 'In Progress', 'Blocked') THEN 1 ELSE 0 END) AS active_duties,
    SUM(CASE WHEN da.status = 'Completed' THEN 1 ELSE 0 END) AS completed_duties
FROM USER u
JOIN CLUB_ROLE cr ON u.user_id = cr.user_id
LEFT JOIN DOMAIN dom ON cr.domain_id = dom.domain_id
LEFT JOIN DUTY_ASSIGNMENT da ON u.user_id = da.user_id
GROUP BY u.user_id, u.name, u.email, cr.club_id, cr.role, dom.domain_name;
"""


def init_sqlite(db_path=None):
    """Creates and seeds the SQLite demo database."""
    if db_path is None:
        rel_path = os.environ.get("SQLITE_PATH", "database/clubops_demo.db")
        db_path = Path(rel_path)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(SQLITE_SCHEMA)

        demo_hash = generate_password_hash("password123", method="pbkdf2:sha256")

        conn.executemany(
            "INSERT INTO CLUB (club_id, club_name, description) VALUES (?, ?, ?)",
            [
                (1, "ACM Student Chapter", "Flagship computing & engineering society organizing hackathons, workshops, and tech talks."),
                (2, "Robotics & AI Guild", "Hands-on hardware, embedded systems, and autonomous robotics club."),
            ],
        )

        conn.executemany(
            "INSERT INTO DOMAIN (domain_id, club_id, domain_name, description) VALUES (?, ?, ?, ?)",
            [
                (1, 1, "Technical", "Web platforms, coding contests, and judging infrastructure"),
                (2, 1, "Design & Media", "Posters, UI/UX assets, stage visuals, and photography"),
                (3, 1, "PR & Sponsorship", "Outreach, industry sponsors, and campus publicity"),
                (4, 1, "Operations & Logistics", "Venues, hardware, catering, and registration desks"),
                (5, 2, "Embedded Systems", "PCB design, sensors, and microcontroller firmware"),
            ],
        )

        conn.executemany(
            "INSERT INTO USER (user_id, name, email, password_hash) VALUES (?, ?, ?, ?)",
            [
                (1, "Aarav Mehta", "president@clubops.edu", demo_hash),
                (2, "Diya Nair", "vp@clubops.edu", demo_hash),
                (3, "Rohan Verma", "techhead@clubops.edu", demo_hash),
                (4, "Sneha Kapoor", "designhead@clubops.edu", demo_hash),
                (5, "Kabir Sharma", "kabir@clubops.edu", demo_hash),
                (6, "Ananya Iyer", "ananya@clubops.edu", demo_hash),
                (7, "Vikram Rao", "vikram@clubops.edu", demo_hash),
            ],
        )

        conn.executemany(
            "INSERT INTO CLUB_ROLE (user_id, club_id, domain_id, role) VALUES (?, ?, ?, ?)",
            [
                (1, 1, None, "President"),
                (2, 1, None, "Vice President"),
                (3, 1, 1, "Domain Head"),
                (4, 1, 2, "Domain Head"),
                (5, 1, 1, "Member"),
                (6, 1, 3, "Member"),
                (7, 2, 5, "President"),
            ],
        )

        conn.executemany(
            "INSERT INTO EVENT (event_id, club_id, event_name, event_date, venue, status) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, 1, "HackSphere 2026", "2026-12-28", "Main Auditorium", "Ongoing"),
                (2, 1, "SQL & Cloud Bootcamp", "2027-01-12", "Seminar Hall B2", "Upcoming"),
                (3, 1, "Annual Tech Orientation", "2026-11-15", "Mini Audi", "Completed"),
                (4, 2, "RoboWars Qualifier", "2027-01-20", "Robotics Arena", "Upcoming"),
            ],
        )

        conn.executemany(
            "INSERT INTO DUTY (duty_id, event_id, domain_id, duty_title, description, priority, due_date, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, 1, 1, "Deploy Hackathon Submission Portal", "Set up registration, team check-in, and judging portal on cloud VM.", "Critical", "2026-12-20", 1),
                (2, 1, 2, "Design Stage Backdrop & ID Badges", "Finalize print-ready 16:9 stage banner and participant lanyards.", "High", "2026-12-18", 4),
                (3, 1, 3, "Confirm Cloud Sponsor Deliverables", "Collect sponsor logos, swag boxes, and mentor schedule.", "High", "2026-12-10", 2),
                (4, 1, 4, "Coordinate Power Strips & Wi-Fi Mesh", "Verify 120 power outlets and backup APs in Main Auditorium.", "Medium", "2026-12-26", 1),
                (5, 2, 1, "Prepare Hands-On SQL Lab Dataset", "Create normalized MySQL exercises and starter repo for attendees.", "Medium", "2027-01-08", 3),
                (6, 3, 2, "Publish Event Recap Reel", "Edit 60-second highlight video and upload to chapter socials.", "Low", "2026-11-20", 4),
                (7, 4, 5, "Calibrate Arena Kill-Switch Relays", "Test emergency RF cutoff switches before safety inspection.", "Critical", "2027-01-15", 7),
            ],
        )

        conn.executemany(
            "INSERT INTO DUTY_ASSIGNMENT (assignment_id, duty_id, user_id, status, notes, updated_by) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, 1, 3, "In Progress", "Backend API live; running load tests.", 3),
                (2, 2, 4, "Completed", "Sent PDF proofs to print vendor.", 4),
                (3, 3, 6, "Blocked", "Waiting on final logo vector from sponsor.", 6),
                (4, 4, 5, "Pending", "Scheduled walkthrough with facility office.", 1),
                (5, 5, 5, "In Progress", "Schema draft ready for review.", 5),
                (6, 6, 4, "Completed", "Published with 1.4k views.", 4),
                (7, 7, 7, "Pending", "Ordered spare 24V relays.", 7),
            ],
        )

        conn.commit()
        print(f"SQLite database initialized at: {db_path}")
    finally:
        conn.close()


def init_mysql():
    """Executes schema.sql and seed.sql against the configured MySQL server."""
    import mysql.connector

    conn = mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "localhost"),
        port=int(os.environ.get("MYSQL_PORT", 3306)),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", "root"),
    )
    cursor = conn.cursor()
    try:
        for sql_file in [BASE_DIR / "database" / "schema.sql", BASE_DIR / "database" / "seed.sql"]:
            sql_text = sql_file.read_text(encoding="utf-8")
            # Handle DELIMITER $$ blocks cleanly
            delimiter = ";"
            buffer = []
            for raw_line in sql_text.splitlines():
                stripped = raw_line.strip()
                if not stripped or stripped.startswith("--"):
                    continue
                if stripped.upper().startswith("DELIMITER "):
                    delimiter = stripped.split(None, 1)[1]
                    continue
                buffer.append(raw_line)
                joined = "\n".join(buffer)
                if joined.rstrip().endswith(delimiter):
                    stmt = joined.rstrip()[: -len(delimiter)].strip()
                    if stmt:
                        cursor.execute(stmt)
                    buffer = []
            leftover = "\n".join(buffer).strip()
            if leftover:
                cursor.execute(leftover)
        conn.commit()
        print("MySQL database 'ClubOpsDB' initialized and seeded successfully.")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize the ClubOps database.")
    parser.add_argument(
        "--backend",
        choices=["sqlite", "mysql"],
        default="sqlite",
        help="Target database backend to initialize (default: sqlite).",
    )
    args = parser.parse_args()

    if args.backend == "mysql":
        init_mysql()
    else:
        init_sqlite()
