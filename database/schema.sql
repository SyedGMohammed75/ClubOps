-- ============================================================================
-- ClubOps: Club Domain Duty Allocation System
-- Relational Database Schema (MySQL 8.0+ / 9.x)
-- Normalized to 3NF / BCNF with Referential Integrity, Views, Triggers & SPs
-- ============================================================================

CREATE DATABASE IF NOT EXISTS ClubOpsDB
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE ClubOpsDB;

-- Clean re-run order (children before parents)
DROP VIEW IF EXISTS v_member_workload;
DROP VIEW IF EXISTS v_domain_progress;
DROP VIEW IF EXISTS v_duty_board;

DROP PROCEDURE IF EXISTS sp_create_and_assign_duty;

DROP TABLE IF EXISTS DUTY_AUDIT_LOG;
DROP TABLE IF EXISTS DUTY_ASSIGNMENT;
DROP TABLE IF EXISTS DUTY;
DROP TABLE IF EXISTS EVENT;
DROP TABLE IF EXISTS CLUB_ROLE;
DROP TABLE IF EXISTS DOMAIN;
DROP TABLE IF EXISTS USER;
DROP TABLE IF EXISTS CLUB;

-- 1. CLUB: Top-level student organizations
CREATE TABLE CLUB (
    club_id INT AUTO_INCREMENT PRIMARY KEY,
    club_name VARCHAR(120) NOT NULL UNIQUE,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 2. DOMAIN: Functional teams/domains inside a club (Technical, Design, PR, etc.)
CREATE TABLE DOMAIN (
    domain_id INT AUTO_INCREMENT PRIMARY KEY,
    club_id INT NOT NULL,
    domain_name VARCHAR(100) NOT NULL,
    description VARCHAR(255),
    UNIQUE KEY uq_club_domain (club_id, domain_name),
    CONSTRAINT fk_domain_club
        FOREIGN KEY (club_id) REFERENCES CLUB(club_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

-- 3. USER: Registered members and club leaders
CREATE TABLE USER (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- 4. CLUB_ROLE: Maps users to a club, optional domain, and RBAC role
CREATE TABLE CLUB_ROLE (
    role_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    club_id INT NOT NULL,
    domain_id INT NULL,
    role ENUM('President', 'Vice President', 'Domain Head', 'Member') NOT NULL DEFAULT 'Member',
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_club (user_id, club_id),
    CONSTRAINT fk_clubrole_user
        FOREIGN KEY (user_id) REFERENCES USER(user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_clubrole_club
        FOREIGN KEY (club_id) REFERENCES CLUB(club_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_clubrole_domain
        FOREIGN KEY (domain_id) REFERENCES DOMAIN(domain_id)
        ON DELETE SET NULL
) ENGINE=InnoDB;

-- 5. EVENT: Club events requiring coordinated execution across domains
CREATE TABLE EVENT (
    event_id INT AUTO_INCREMENT PRIMARY KEY,
    club_id INT NOT NULL,
    event_name VARCHAR(150) NOT NULL,
    event_date DATE NOT NULL,
    venue VARCHAR(150),
    status ENUM('Upcoming', 'Ongoing', 'Completed', 'Cancelled') NOT NULL DEFAULT 'Upcoming',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_event_club
        FOREIGN KEY (club_id) REFERENCES CLUB(club_id)
        ON DELETE CASCADE
) ENGINE=InnoDB;

-- 6. DUTY: Specific tasks defined under an event and domain
CREATE TABLE DUTY (
    duty_id INT AUTO_INCREMENT PRIMARY KEY,
    event_id INT NOT NULL,
    domain_id INT NOT NULL,
    duty_title VARCHAR(180) NOT NULL,
    description TEXT,
    priority ENUM('Low', 'Medium', 'High', 'Critical') NOT NULL DEFAULT 'Medium',
    due_date DATE NULL,
    created_by INT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_duty_event
        FOREIGN KEY (event_id) REFERENCES EVENT(event_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_duty_domain
        FOREIGN KEY (domain_id) REFERENCES DOMAIN(domain_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_duty_creator
        FOREIGN KEY (created_by) REFERENCES USER(user_id)
        ON DELETE SET NULL
) ENGINE=InnoDB;

-- 7. DUTY_ASSIGNMENT: Many-to-many resolution between DUTY and USER with status tracking
CREATE TABLE DUTY_ASSIGNMENT (
    assignment_id INT AUTO_INCREMENT PRIMARY KEY,
    duty_id INT NOT NULL,
    user_id INT NOT NULL,
    status ENUM('Pending', 'In Progress', 'Completed', 'Blocked') NOT NULL DEFAULT 'Pending',
    notes VARCHAR(500),
    updated_by INT NULL,
    assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_updated TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_duty_user (duty_id, user_id),
    CONSTRAINT fk_assignment_duty
        FOREIGN KEY (duty_id) REFERENCES DUTY(duty_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_assignment_user
        FOREIGN KEY (user_id) REFERENCES USER(user_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_assignment_updater
        FOREIGN KEY (updated_by) REFERENCES USER(user_id)
        ON DELETE SET NULL
) ENGINE=InnoDB;

-- 8. DUTY_AUDIT_LOG: Trigger-populated immutable audit trail of assignment status changes
CREATE TABLE DUTY_AUDIT_LOG (
    log_id INT AUTO_INCREMENT PRIMARY KEY,
    assignment_id INT NOT NULL,
    old_status VARCHAR(30) NULL,
    new_status VARCHAR(30) NOT NULL,
    changed_by INT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_assignment
        FOREIGN KEY (assignment_id) REFERENCES DUTY_ASSIGNMENT(assignment_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_audit_user
        FOREIGN KEY (changed_by) REFERENCES USER(user_id)
        ON DELETE SET NULL
) ENGINE=InnoDB;

-- ============================================================================
-- INDEXES FOR QUERY PERFORMANCE
-- ============================================================================
CREATE INDEX idx_event_club ON EVENT(club_id, event_date);
CREATE INDEX idx_duty_event_domain ON DUTY(event_id, domain_id);
CREATE INDEX idx_duty_due_date ON DUTY(due_date);
CREATE INDEX idx_assignment_status ON DUTY_ASSIGNMENT(status);
CREATE INDEX idx_assignment_user ON DUTY_ASSIGNMENT(user_id);
CREATE INDEX idx_audit_assignment ON DUTY_AUDIT_LOG(assignment_id, changed_at);

-- ============================================================================
-- TRIGGERS FOR AUTOMATIC AUDIT LOGGING
-- ============================================================================
DELIMITER $$

CREATE TRIGGER trg_duty_status_insert
AFTER INSERT ON DUTY_ASSIGNMENT
FOR EACH ROW
BEGIN
    INSERT INTO DUTY_AUDIT_LOG (assignment_id, old_status, new_status, changed_by)
    VALUES (NEW.assignment_id, NULL, NEW.status, NEW.updated_by);
END$$

CREATE TRIGGER trg_duty_status_update
AFTER UPDATE ON DUTY_ASSIGNMENT
FOR EACH ROW
BEGIN
    IF OLD.status <> NEW.status THEN
        INSERT INTO DUTY_AUDIT_LOG (assignment_id, old_status, new_status, changed_by)
        VALUES (NEW.assignment_id, OLD.status, NEW.status, NEW.updated_by);
    END IF;
END$$

-- ============================================================================
-- STORED PROCEDURE: Transactional Duty Creation + Assignment
-- ============================================================================
CREATE PROCEDURE sp_create_and_assign_duty(
    IN p_event_id INT,
    IN p_domain_id INT,
    IN p_duty_title VARCHAR(180),
    IN p_description TEXT,
    IN p_priority VARCHAR(20),
    IN p_due_date DATE,
    IN p_created_by INT,
    IN p_assignee_id INT,
    IN p_notes VARCHAR(500)
)
BEGIN
    DECLARE v_duty_id INT;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
        INSERT INTO DUTY (event_id, domain_id, duty_title, description, priority, due_date, created_by)
        VALUES (p_event_id, p_domain_id, p_duty_title, p_description, p_priority, p_due_date, p_created_by);

        SET v_duty_id = LAST_INSERT_ID();

        INSERT INTO DUTY_ASSIGNMENT (duty_id, user_id, status, notes, updated_by)
        VALUES (v_duty_id, p_assignee_id, 'Pending', p_notes, p_created_by);
    COMMIT;
END$$

DELIMITER ;

-- ============================================================================
-- ANALYTICAL & REPORTING VIEWS
-- ============================================================================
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
