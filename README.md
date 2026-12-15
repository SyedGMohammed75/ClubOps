# ClubOps — Club Domain Duty Allocation System

**ClubOps** is a full-stack **Database Management System (DBMS)** web application built with **Flask**, **MySQL**, and **SQLite (demo fallback)** for managing student club operations, event duties, domain accountability, and role-based workflows.

It elevates club coordination with a normalized **3NF relational schema**, **database triggers** for immutable audit logging, **SQL aggregation views** for workload analytics, **club-scoped Role-Based Access Control (RBAC)**, and a responsive **Bootstrap 5** dashboard.

---

## Key Features

- **Normalized Relational Schema (3NF)**: Cleanly separates `CLUB`, `DOMAIN`, `USER`, `CLUB_ROLE`, `EVENT`, `DUTY`, `DUTY_ASSIGNMENT`, and `DUTY_AUDIT_LOG` with cascading foreign keys, `UNIQUE` constraints, and `CHECK`/`ENUM` rules.
- **Database Triggers & Audit Trail**: `trg_duty_status_insert` and `trg_duty_status_update` automatically capture every status change (`old_status -> new_status`, `changed_by`, `changed_at`) inside `DUTY_AUDIT_LOG`.
- **SQL Aggregation Views**:
  - `v_duty_board`: Denormalized join view powering filtered duty lookups.
  - `v_domain_progress`: Real-time domain completion percentages and status counts.
  - `v_member_workload`: Per-member active vs. completed duty distribution.
- **Stored Procedure**: `sp_create_and_assign_duty` executes atomic duty creation + assignment inside a MySQL transaction.
- **Multi-Club Isolation & RBAC**: Scopes every query and mutation to the authenticated user's `club_id` and role (`President`, `Vice President`, `Domain Head`, `Member`).
- **Interactive Dashboard**:
  - Live search, filtering by status/domain/event/my duties/overdue, and **CSV export**.
  - Priority tiers (`Low`, `Medium`, `High`, `Critical`) with automatic overdue detection.
  - Progress notes, event/domain creation modals, workload analytics, and audit timeline.
- **Dual Database Support (`auto` / `mysql` / `sqlite`)**: Connects to **MySQL** in production and automatically initializes a seeded **SQLite** demo database (`database/clubops_demo.db`) if MySQL is not running locally.

---

## Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    CLUB ||--o{ DOMAIN : has
    CLUB ||--o{ EVENT : organizes
    CLUB ||--o{ CLUB_ROLE : defines
    USER ||--o{ CLUB_ROLE : holds
    DOMAIN ||--o{ CLUB_ROLE : scopes
    EVENT ||--o{ DUTY : requires
    DOMAIN ||--o{ DUTY : owns
    USER ||--o{ DUTY : creates
    DUTY ||--o{ DUTY_ASSIGNMENT : assigned_via
    USER ||--o{ DUTY_ASSIGNMENT : assigned_to
    DUTY_ASSIGNMENT ||--o{ DUTY_AUDIT_LOG : audited_in

    CLUB {
        int club_id PK
        varchar club_name UK
        text description
        timestamp created_at
    }
    DOMAIN {
        int domain_id PK
        int club_id FK
        varchar domain_name
        varchar description
    }
    USER {
        int user_id PK
        varchar name
        varchar email UK
        varchar password_hash
        timestamp created_at
    }
    CLUB_ROLE {
        int role_id PK
        int user_id FK
        int club_id FK
        int domain_id FK
        enum role
    }
    EVENT {
        int event_id PK
        int club_id FK
        varchar event_name
        date event_date
        varchar venue
        enum status
    }
    DUTY {
        int duty_id PK
        int event_id FK
        int domain_id FK
        varchar duty_title
        enum priority
        date due_date
        int created_by FK
    }
    DUTY_ASSIGNMENT {
        int assignment_id PK
        int duty_id FK
        int user_id FK
        enum status
        varchar notes
        int updated_by FK
        timestamp last_updated
    }
    DUTY_AUDIT_LOG {
        int log_id PK
        int assignment_id FK
        varchar old_status
        varchar new_status
        int changed_by FK
        timestamp changed_at
    }
```

---

## Role-Based Access Control (RBAC) Matrix

| Capability | President / Vice President | Domain Head | Member |
| :--- | :---: | :---: | :---: |
| View club duties, analytics & audit trail | All club domains | All club domains | All club domains |
| Create Events & Domains | Yes | No | No |
| Create / Assign Duties | Any club domain | Own domain only | No |
| Update Duty Status & Progress Notes | Any club duty | Own domain duties | Own assigned duties |
| Delete Duty Assignments | Any club duty | Own domain duties | No |
| Export Filtered Duties to CSV | Yes | Yes | Yes |

---

## Tech Stack

- **Backend**: Python 3.11+, Flask, Werkzeug (`pbkdf2:sha256` password hashing), `python-dotenv`
- **Database**: MySQL 8.0+ / 9.x (`mysql-connector-python`) & SQLite 3 (demo/auto-fallback)
- **Frontend**: HTML5, Bootstrap 5.3, Font Awesome 6, Vanilla ES6+ JavaScript

---

## Project Structure

```text
ClubOps/
├── app.py                  # Flask application, RBAC decorators, REST & template routes
├── db_config.py            # Environment-driven MySQL + SQLite fallback connection layer
├── init_db.py              # CLI utility to initialize/seed SQLite or MySQL databases
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── database/
│   ├── schema.sql          # MySQL DDL: tables, FKs, indexes, triggers, views, SPs
│   └── seed.sql            # Sample clubs, domains, users, events, and duties
├── static/
│   ├── script.js           # XSS-safe dashboard UI, filters, modals, analytics & audit views
│   └── style.css           # Custom styling and badge contrast system
├── templates/
│   ├── index.html          # Landing page
│   ├── login.html          # Sign-in page with quick demo account helpers
│   ├── register.html       # Self-service club member registration
│   └── dashboard.html      # Tabbed operational dashboard
└── tests/
    └── test_app.py         # Integration tests for auth, RBAC, isolation, triggers & views
```

---

## Quick Start

### 1. Clone & Install Dependencies

```bash
git clone https://github.com/SyedGMohammed75/ClubOps.git
cd ClubOps
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment (Optional for Demo)

Copy `.env.example` to `.env` and update credentials if using MySQL:

```bash
cp .env.example .env
```

- `DB_BACKEND=auto` (default): Uses MySQL if reachable, otherwise automatically creates & seeds `database/clubops_demo.db` in SQLite.
- `DB_BACKEND=mysql`: Strictly uses MySQL.
- `DB_BACKEND=sqlite`: Strictly uses local SQLite.

### 3. Initialize the Database

**Option A — SQLite Demo Mode (zero setup):**

```bash
python init_db.py --backend sqlite
```

**Option B — MySQL Server:**

```bash
# Using Python initializer (reads MYSQL_* from .env):
python init_db.py --backend mysql

# Or directly via MySQL CLI:
mysql -u root -p < database/schema.sql
mysql -u root -p < database/seed.sql
```

### 4. Run the Application

```bash
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

### Demo Credentials

All seeded demo accounts use password **`password123`**:

| Role | Email | Club |
| :--- | :--- | :--- |
| President | `president@clubops.edu` | ACM Student Chapter |
| Vice President | `vp@clubops.edu` | ACM Student Chapter |
| Domain Head (Technical) | `techhead@clubops.edu` | ACM Student Chapter |
| Domain Head (Design) | `designhead@clubops.edu` | ACM Student Chapter |
| Member | `kabir@clubops.edu` | ACM Student Chapter |
| President (Club 2) | `vikram@clubops.edu` | Robotics & AI Guild |

---

## Running Tests

```bash
python -m unittest discover -s tests -v
```

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check and active DB backend (`mysql` / `sqlite`) |
| `GET, POST` | `/login` | User authentication |
| `GET, POST` | `/register` | New member registration |
| `GET` | `/api/metadata` | Active club's domains, events, and members |
| `GET` | `/get_duties` | Filtered duty assignments (`status`, `domain_id`, `event_id`, `mine`, `overdue`, `q`) |
| `POST` | `/api/duties` | Create and assign a new duty (Leaders only) |
| `POST` | `/update_status` | Update status and optional progress notes (RBAC-scoped) |
| `DELETE` | `/api/duties/<id>` | Remove a duty assignment (Leaders only) |
| `GET, POST` | `/api/events` | List or create club events (Executives create) |
| `POST` | `/api/domains` | Add a club domain (Executives only) |
| `GET` | `/api/analytics` | Query `v_domain_progress` and `v_member_workload` SQL views |
| `GET` | `/api/audit_logs` | Fetch trigger-generated `DUTY_AUDIT_LOG` history |
| `GET` | `/api/duties/export` | Download filtered duties as CSV |
