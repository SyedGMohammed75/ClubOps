import csv
import io
import os
from datetime import date
from functools import wraps

from flask import (
    Flask,
    Response,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from db_config import get_connection

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "clubops-dev-secret-change-me")

VALID_STATUSES = ("Pending", "In Progress", "Completed", "Blocked")
VALID_PRIORITIES = ("Low", "Medium", "High", "Critical")
VALID_EVENT_STATUSES = ("Upcoming", "Ongoing", "Completed", "Cancelled")
LEADER_ROLES = ("President", "Vice President", "Domain Head")
EXECUTIVE_ROLES = ("President", "Vice President")


def is_logged_in():
    return "user_id" in session


def login_required(f):
    """Decorator ensuring a valid user session exists."""

    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_logged_in():
            if request.path.startswith("/api/") or request.path in ("/get_duties", "/update_status"):
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    return decorated


def roles_required(*allowed_roles):
    """Decorator enforcing role-based access control."""

    def wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not is_logged_in():
                return jsonify({"error": "Unauthorized"}), 401
            if session.get("role") not in allowed_roles:
                return jsonify({"error": "Permission denied for your role."}), 403
            return f(*args, **kwargs)

        return decorated

    return wrapper


def _with_db(callback):
    """Opens a DB connection, passes (conn, cursor) to callback, and guarantees cleanup."""
    conn = get_connection()
    if not conn:
        return jsonify({"error": "Database Connection Error"}), 500
    cursor = conn.cursor(dictionary=True)
    try:
        return callback(conn, cursor)
    finally:
        cursor.close()
        conn.close()


def _serialize_dates(row):
    """Converts date/datetime values to ISO strings for JSON serialization."""
    for key, val in row.items():
        if hasattr(val, "isoformat"):
            row[key] = val.isoformat()
    return row


@app.route("/health")
def health():
    conn = get_connection()
    if not conn:
        return jsonify({"status": "error", "database": "disconnected"}), 500
    backend = getattr(conn, "backend", "unknown")
    conn.close()
    return jsonify({"status": "ok", "database": backend})


@app.route("/")
def index():
    if is_logged_in():
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if not email or not password:
            return render_template("login.html", error="Email and password are required.")

        conn = get_connection()
        if not conn:
            return render_template("login.html", error="Database connection error."), 500

        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT user_id, name, email, password_hash FROM USER WHERE LOWER(email) = %s",
                (email,),
            )
            user = cursor.fetchone()

            if user and check_password_hash(user["password_hash"], password):
                cursor.execute(
                    """
                    SELECT cr.role, cr.club_id, cr.domain_id, c.club_name, dom.domain_name
                    FROM CLUB_ROLE cr
                    JOIN CLUB c ON cr.club_id = c.club_id
                    LEFT JOIN DOMAIN dom ON cr.domain_id = dom.domain_id
                    WHERE cr.user_id = %s
                    LIMIT 1
                    """,
                    (user["user_id"],),
                )
                role_info = cursor.fetchone()

                session.clear()
                session["user_id"] = user["user_id"]
                session["name"] = user["name"]
                session["email"] = user["email"]
                session["role"] = role_info["role"] if role_info else "Member"
                session["club_id"] = role_info["club_id"] if role_info else 1
                session["club_name"] = role_info["club_name"] if role_info else "ClubOps"
                session["domain_id"] = role_info["domain_id"] if role_info else None
                session["domain_name"] = role_info["domain_name"] if role_info else None
                return redirect(url_for("dashboard"))

            return render_template("login.html", error="Invalid email or password."), 401
        finally:
            cursor.close()
            conn.close()

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    conn = get_connection()
    if not conn:
        return "Database Connection Error", 500
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("SELECT club_id, club_name FROM CLUB ORDER BY club_name")
        clubs = cursor.fetchall()
        cursor.execute("SELECT domain_id, club_id, domain_name FROM DOMAIN ORDER BY domain_name")
        domains = cursor.fetchall()

        if request.method == "POST":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            club_id = request.form.get("club_id", type=int)
            domain_id = request.form.get("domain_id", type=int) or None

            if not name or not email or len(password) < 6 or not club_id:
                return render_template(
                    "register.html",
                    clubs=clubs,
                    domains=domains,
                    error="Please fill all fields (password must be at least 6 characters).",
                ), 400

            cursor.execute("SELECT user_id FROM USER WHERE LOWER(email) = %s", (email,))
            if cursor.fetchone():
                return render_template(
                    "register.html",
                    clubs=clubs,
                    domains=domains,
                    error="An account with this email already exists.",
                ), 409

            pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
            cursor.execute(
                "INSERT INTO USER (name, email, password_hash) VALUES (%s, %s, %s)",
                (name, email, pw_hash),
            )
            user_id = cursor.lastrowid

            cursor.execute(
                "INSERT INTO CLUB_ROLE (user_id, club_id, domain_id, role) VALUES (%s, %s, %s, 'Member')",
                (user_id, club_id, domain_id),
            )
            conn.commit()
            return redirect(url_for("login", registered="1"))

        return render_template("register.html", clubs=clubs, domains=domains)
    finally:
        cursor.close()
        conn.close()


@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_connection()
    backend = getattr(conn, "backend", "mysql") if conn else "unknown"
    if conn:
        conn.close()

    return render_template(
        "dashboard.html",
        user_id=session.get("user_id"),
        name=session.get("name"),
        role=session.get("role"),
        club_name=session.get("club_name", "ClubOps"),
        domain_id=session.get("domain_id"),
        domain_name=session.get("domain_name"),
        db_backend=backend,
    )


@app.route("/api/metadata")
@login_required
def get_metadata():
    club_id = session.get("club_id")

    def query_meta(conn, cursor):
        cursor.execute(
            "SELECT domain_id, domain_name, description FROM DOMAIN WHERE club_id = %s ORDER BY domain_name",
            (club_id,),
        )
        domains = cursor.fetchall()

        cursor.execute(
            """
            SELECT event_id, event_name, event_date, venue, status
            FROM EVENT
            WHERE club_id = %s
            ORDER BY event_date DESC
            """,
            (club_id,),
        )
        events = [_serialize_dates(e) for e in cursor.fetchall()]

        cursor.execute(
            """
            SELECT u.user_id, u.name, u.email, cr.role, cr.domain_id, dom.domain_name
            FROM USER u
            JOIN CLUB_ROLE cr ON u.user_id = cr.user_id
            LEFT JOIN DOMAIN dom ON cr.domain_id = dom.domain_id
            WHERE cr.club_id = %s
            ORDER BY u.name
            """,
            (club_id,),
        )
        members = cursor.fetchall()

        return jsonify(
            {
                "club_id": club_id,
                "club_name": session.get("club_name"),
                "db_backend": getattr(conn, "backend", "unknown"),
                "domains": domains,
                "events": events,
                "members": members,
            }
        )

    return _with_db(query_meta)


def _fetch_filtered_duties(cursor, club_id, args, current_user_id):
    """Queries v_duty_board scoped to the active club with optional filters."""
    clauses = ["club_id = %s"]
    params = [club_id]

    status = args.get("status")
    if status and status in VALID_STATUSES:
        clauses.append("status = %s")
        params.append(status)

    domain_id = args.get("domain_id", type=int)
    if domain_id:
        clauses.append("domain_id = %s")
        params.append(domain_id)

    event_id = args.get("event_id", type=int)
    if event_id:
        clauses.append("event_id = %s")
        params.append(event_id)

    priority = args.get("priority")
    if priority and priority in VALID_PRIORITIES:
        clauses.append("priority = %s")
        params.append(priority)

    if args.get("mine") == "true":
        clauses.append("user_id = %s")
        params.append(current_user_id)

    search = (args.get("q") or "").strip().lower()
    if search:
        clauses.append("(LOWER(duty_title) LIKE %s OR LOWER(user_name) LIKE %s OR LOWER(event_name) LIKE %s)")
        like = f"%{search}%"
        params.extend([like, like, like])

    where_sql = " AND ".join(clauses)
    query = f"""
        SELECT assignment_id, duty_id, user_id, user_name, user_email,
               duty_title, duty_description, priority, due_date,
               status, notes, assigned_at, last_updated,
               event_id, event_name, event_date,
               club_id, club_name, domain_id, domain_name
        FROM v_duty_board
        WHERE {where_sql}
        ORDER BY
            CASE status
                WHEN 'Blocked' THEN 1
                WHEN 'In Progress' THEN 2
                WHEN 'Pending' THEN 3
                ELSE 4
            END,
            CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
            due_date ASC,
            assignment_id DESC
    """
    cursor.execute(query, tuple(params))
    rows = cursor.fetchall()

    today_str = date.today().isoformat()
    for row in rows:
        _serialize_dates(row)
        due = row.get("due_date")
        row["is_overdue"] = bool(due and due < today_str and row.get("status") != "Completed")

    if args.get("overdue") == "true":
        rows = [r for r in rows if r["is_overdue"]]

    return rows


@app.route("/get_duties")
@login_required
def get_duties():
    club_id = session.get("club_id")
    user_id = session.get("user_id")

    def run(conn, cursor):
        duties = _fetch_filtered_duties(cursor, club_id, request.args, user_id)
        return jsonify(duties)

    return _with_db(run)


@app.route("/api/duties", methods=["POST"])
@roles_required(*LEADER_ROLES)
def create_duty():
    data = request.get_json(silent=True) or {}
    duty_title = (data.get("duty_title") or "").strip()
    description = (data.get("description") or "").strip()
    event_id = data.get("event_id")
    domain_id = data.get("domain_id")
    assignee_id = data.get("assignee_id")
    priority = data.get("priority") or "Medium"
    due_date = (data.get("due_date") or "").strip() or None
    notes = (data.get("notes") or "").strip()

    if not duty_title or not event_id or not domain_id or not assignee_id:
        return jsonify({"error": "Title, event, domain, and assignee are required."}), 400
    if priority not in VALID_PRIORITIES:
        return jsonify({"error": "Invalid priority value."}), 400

    club_id = session.get("club_id")
    user_role = session.get("role")
    user_domain_id = session.get("domain_id")

    if user_role == "Domain Head" and user_domain_id and int(domain_id) != int(user_domain_id):
        return jsonify({"error": "Domain Heads can only create duties within their own domain."}), 403

    def run(conn, cursor):
        cursor.execute("SELECT event_id FROM EVENT WHERE event_id = %s AND club_id = %s", (event_id, club_id))
        if not cursor.fetchone():
            return jsonify({"error": "Event not found in your club."}), 404

        cursor.execute("SELECT domain_id FROM DOMAIN WHERE domain_id = %s AND club_id = %s", (domain_id, club_id))
        if not cursor.fetchone():
            return jsonify({"error": "Domain not found in your club."}), 404

        cursor.execute("SELECT user_id FROM CLUB_ROLE WHERE user_id = %s AND club_id = %s", (assignee_id, club_id))
        if not cursor.fetchone():
            return jsonify({"error": "Assignee does not belong to your club."}), 404

        try:
            cursor.execute(
                """
                INSERT INTO DUTY (event_id, domain_id, duty_title, description, priority, due_date, created_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (event_id, domain_id, duty_title, description, priority, due_date, session.get("user_id")),
            )
            duty_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO DUTY_ASSIGNMENT (duty_id, user_id, status, notes, updated_by)
                VALUES (%s, %s, 'Pending', %s, %s)
                """,
                (duty_id, assignee_id, notes, session.get("user_id")),
            )
            assignment_id = cursor.lastrowid
            conn.commit()
            return jsonify({"message": "Duty created and assigned.", "assignment_id": assignment_id}), 201
        except Exception as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 500

    return _with_db(run)


@app.route("/update_status", methods=["POST"])
@login_required
def update_status():
    data = request.get_json(silent=True) or {}
    assignment_id = data.get("assignment_id")
    new_status = data.get("status")
    notes = data.get("notes")

    if not assignment_id or not new_status:
        return jsonify({"error": "Missing assignment_id or status."}), 400
    if new_status not in VALID_STATUSES:
        return jsonify({"error": f"Invalid status. Must be one of: {', '.join(VALID_STATUSES)}"}), 400

    club_id = session.get("club_id")
    user_id = session.get("user_id")
    user_role = session.get("role")
    user_domain_id = session.get("domain_id")

    def run(conn, cursor):
        cursor.execute(
            """
            SELECT da.assignment_id, da.user_id, da.status, d.domain_id, e.club_id
            FROM DUTY_ASSIGNMENT da
            JOIN DUTY d ON da.duty_id = d.duty_id
            JOIN EVENT e ON d.event_id = e.event_id
            WHERE da.assignment_id = %s AND e.club_id = %s
            """,
            (assignment_id, club_id),
        )
        existing = cursor.fetchone()
        if not existing:
            return jsonify({"error": "Duty assignment not found in your club."}), 404

        is_owner = existing["user_id"] == user_id
        is_executive = user_role in EXECUTIVE_ROLES
        is_matching_domain_head = user_role == "Domain Head" and (
            not user_domain_id or existing["domain_id"] == user_domain_id
        )

        if not (is_executive or is_matching_domain_head or is_owner):
            return jsonify({"error": "Permission denied. You can only update your own duties."}), 403

        if notes is not None:
            cursor.execute(
                """
                UPDATE DUTY_ASSIGNMENT
                SET status = %s, notes = %s, updated_by = %s, last_updated = CURRENT_TIMESTAMP
                WHERE assignment_id = %s
                """,
                (new_status, notes.strip(), user_id, assignment_id),
            )
        else:
            cursor.execute(
                """
                UPDATE DUTY_ASSIGNMENT
                SET status = %s, updated_by = %s, last_updated = CURRENT_TIMESTAMP
                WHERE assignment_id = %s
                """,
                (new_status, user_id, assignment_id),
            )
        conn.commit()
        return jsonify({"message": "Status updated successfully."})

    return _with_db(run)


@app.route("/api/duties/<int:assignment_id>", methods=["DELETE"])
@roles_required(*LEADER_ROLES)
def delete_duty(assignment_id):
    club_id = session.get("club_id")
    user_role = session.get("role")
    user_domain_id = session.get("domain_id")

    def run(conn, cursor):
        cursor.execute(
            """
            SELECT da.assignment_id, da.duty_id, d.domain_id
            FROM DUTY_ASSIGNMENT da
            JOIN DUTY d ON da.duty_id = d.duty_id
            JOIN EVENT e ON d.event_id = e.event_id
            WHERE da.assignment_id = %s AND e.club_id = %s
            """,
            (assignment_id, club_id),
        )
        row = cursor.fetchone()
        if not row:
            return jsonify({"error": "Duty assignment not found."}), 404

        if user_role == "Domain Head" and user_domain_id and row["domain_id"] != user_domain_id:
            return jsonify({"error": "Domain Heads can only delete duties in their own domain."}), 403

        try:
            cursor.execute("DELETE FROM DUTY_ASSIGNMENT WHERE assignment_id = %s", (assignment_id,))
            cursor.execute("SELECT COUNT(*) AS cnt FROM DUTY_ASSIGNMENT WHERE duty_id = %s", (row["duty_id"],))
            remaining = cursor.fetchone()["cnt"]
            if remaining == 0:
                cursor.execute("DELETE FROM DUTY WHERE duty_id = %s", (row["duty_id"],))
            conn.commit()
            return jsonify({"message": "Duty deleted successfully."})
        except Exception as exc:
            conn.rollback()
            return jsonify({"error": str(exc)}), 500

    return _with_db(run)


@app.route("/api/events", methods=["GET", "POST"])
@login_required
def manage_events():
    club_id = session.get("club_id")

    if request.method == "GET":
        def get_list(conn, cursor):
            cursor.execute(
                """
                SELECT e.event_id, e.event_name, e.event_date, e.venue, e.status,
                       COUNT(da.assignment_id) AS duty_count,
                       SUM(CASE WHEN da.status = 'Completed' THEN 1 ELSE 0 END) AS completed_count
                FROM EVENT e
                LEFT JOIN DUTY d ON e.event_id = d.event_id
                LEFT JOIN DUTY_ASSIGNMENT da ON d.duty_id = da.duty_id
                WHERE e.club_id = %s
                GROUP BY e.event_id, e.event_name, e.event_date, e.venue, e.status
                ORDER BY e.event_date DESC
                """,
                (club_id,),
            )
            return jsonify([_serialize_dates(r) for r in cursor.fetchall()])

        return _with_db(get_list)

    if session.get("role") not in EXECUTIVE_ROLES:
        return jsonify({"error": "Only Presidents or Vice Presidents can create events."}), 403

    data = request.get_json(silent=True) or {}
    event_name = (data.get("event_name") or "").strip()
    event_date = (data.get("event_date") or "").strip()
    venue = (data.get("venue") or "").strip()
    status = data.get("status") or "Upcoming"

    if not event_name or not event_date:
        return jsonify({"error": "Event name and date are required."}), 400
    if status not in VALID_EVENT_STATUSES:
        return jsonify({"error": "Invalid event status."}), 400

    def create_event(conn, cursor):
        cursor.execute(
            """
            INSERT INTO EVENT (club_id, event_name, event_date, venue, status)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (club_id, event_name, event_date, venue, status),
        )
        conn.commit()
        return jsonify({"message": "Event created.", "event_id": cursor.lastrowid}), 201

    return _with_db(create_event)


@app.route("/api/domains", methods=["POST"])
@roles_required(*EXECUTIVE_ROLES)
def create_domain():
    data = request.get_json(silent=True) or {}
    domain_name = (data.get("domain_name") or "").strip()
    description = (data.get("description") or "").strip()
    club_id = session.get("club_id")

    if not domain_name:
        return jsonify({"error": "Domain name is required."}), 400

    def run(conn, cursor):
        cursor.execute(
            "SELECT domain_id FROM DOMAIN WHERE club_id = %s AND LOWER(domain_name) = %s",
            (club_id, domain_name.lower()),
        )
        if cursor.fetchone():
            return jsonify({"error": "A domain with that name already exists in your club."}), 409

        cursor.execute(
            "INSERT INTO DOMAIN (club_id, domain_name, description) VALUES (%s, %s, %s)",
            (club_id, domain_name, description),
        )
        conn.commit()
        return jsonify({"message": "Domain created.", "domain_id": cursor.lastrowid}), 201

    return _with_db(run)


@app.route("/api/analytics")
@login_required
def get_analytics():
    club_id = session.get("club_id")

    def run(conn, cursor):
        cursor.execute(
            """
            SELECT domain_id, domain_name, total_duties, pending_count,
                   in_progress_count, completed_count, blocked_count, completion_rate
            FROM v_domain_progress
            WHERE club_id = %s
            ORDER BY total_duties DESC, domain_name
            """,
            (club_id,),
        )
        domain_progress = cursor.fetchall()

        cursor.execute(
            """
            SELECT user_id, user_name, email, role, domain_name,
                   total_assigned, active_duties, completed_duties
            FROM v_member_workload
            WHERE club_id = %s
            ORDER BY active_duties DESC, total_assigned DESC, user_name
            """,
            (club_id,),
        )
        member_workload = cursor.fetchall()

        return jsonify(
            {
                "domain_progress": domain_progress,
                "member_workload": member_workload,
            }
        )

    return _with_db(run)


@app.route("/api/audit_logs")
@login_required
def get_audit_logs():
    club_id = session.get("club_id")

    def run(conn, cursor):
        cursor.execute(
            """
            SELECT l.log_id, l.assignment_id, l.old_status, l.new_status, l.changed_at,
                   d.duty_title, e.event_name,
                   assignee.name AS assignee_name,
                   actor.name AS changed_by_name
            FROM DUTY_AUDIT_LOG l
            JOIN DUTY_ASSIGNMENT da ON l.assignment_id = da.assignment_id
            JOIN DUTY d ON da.duty_id = d.duty_id
            JOIN EVENT e ON d.event_id = e.event_id
            JOIN USER assignee ON da.user_id = assignee.user_id
            LEFT JOIN USER actor ON l.changed_by = actor.user_id
            WHERE e.club_id = %s
            ORDER BY l.changed_at DESC, l.log_id DESC
            LIMIT 50
            """,
            (club_id,),
        )
        rows = [_serialize_dates(r) for r in cursor.fetchall()]
        return jsonify(rows)

    return _with_db(run)


@app.route("/api/duties/export")
@login_required
def export_duties_csv():
    club_id = session.get("club_id")
    user_id = session.get("user_id")

    def run(conn, cursor):
        duties = _fetch_filtered_duties(cursor, club_id, request.args, user_id)
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            ["Assignment ID", "Assignee", "Email", "Duty Title", "Domain", "Event", "Priority", "Due Date", "Status", "Notes"]
        )
        for d in duties:
            writer.writerow(
                [
                    d["assignment_id"],
                    d["user_name"],
                    d["user_email"],
                    d["duty_title"],
                    d["domain_name"],
                    d["event_name"],
                    d["priority"],
                    d["due_date"] or "",
                    d["status"],
                    d["notes"] or "",
                ]
            )
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=clubops_duties.csv"},
        )

    return _with_db(run)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(debug=debug_mode)
