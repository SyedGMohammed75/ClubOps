-- ============================================================================
-- ClubOps: Sample Seed Data
-- Demo Password for all seeded accounts: password123
-- ============================================================================

USE ClubOpsDB;

INSERT INTO CLUB (club_id, club_name, description) VALUES
(1, 'ACM Student Chapter', 'Flagship computing & engineering society organizing hackathons, workshops, and tech talks.'),
(2, 'Robotics & AI Guild', 'Hands-on hardware, embedded systems, and autonomous robotics club.');

INSERT INTO DOMAIN (domain_id, club_id, domain_name, description) VALUES
(1, 1, 'Technical', 'Web platforms, coding contests, and judging infrastructure'),
(2, 1, 'Design & Media', 'Posters, UI/UX assets, stage visuals, and photography'),
(3, 1, 'PR & Sponsorship', 'Outreach, industry sponsors, and campus publicity'),
(4, 1, 'Operations & Logistics', 'Venues, hardware, catering, and registration desks'),
(5, 2, 'Embedded Systems', 'PCB design, sensors, and microcontroller firmware');

-- Password for all demo users: "password123"
INSERT INTO USER (user_id, name, email, password_hash) VALUES
(1, 'Aarav Mehta', 'president@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(2, 'Diya Nair', 'vp@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(3, 'Rohan Verma', 'techhead@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(4, 'Sneha Kapoor', 'designhead@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(5, 'Kabir Sharma', 'kabir@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(6, 'Ananya Iyer', 'ananya@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b'),
(7, 'Vikram Rao', 'vikram@clubops.edu', 'pbkdf2:sha256:1000000$AGZJurGxYrBcNYfM$12efbce1c655fac40acaef03270b21ebe0530e6e1f27d92a010869de9c89545b');

INSERT INTO CLUB_ROLE (user_id, club_id, domain_id, role) VALUES
(1, 1, NULL, 'President'),
(2, 1, NULL, 'Vice President'),
(3, 1, 1, 'Domain Head'),
(4, 1, 2, 'Domain Head'),
(5, 1, 1, 'Member'),
(6, 1, 3, 'Member'),
(7, 2, 5, 'President');

INSERT INTO EVENT (event_id, club_id, event_name, event_date, venue, status) VALUES
(1, 1, 'HackSphere 2026', '2026-12-28', 'Main Auditorium', 'Ongoing'),
(2, 1, 'SQL & Cloud Bootcamp', '2027-01-12', 'Seminar Hall B2', 'Upcoming'),
(3, 1, 'Annual Tech Orientation', '2026-11-15', 'Mini Audi', 'Completed'),
(4, 2, 'RoboWars Qualifier', '2027-01-20', 'Robotics Arena', 'Upcoming');

INSERT INTO DUTY (duty_id, event_id, domain_id, duty_title, description, priority, due_date, created_by) VALUES
(1, 1, 1, 'Deploy Hackathon Submission Portal', 'Set up registration, team check-in, and judging portal on cloud VM.', 'Critical', '2026-12-20', 1),
(2, 1, 2, 'Design Stage Backdrop & ID Badges', 'Finalize print-ready 16:9 stage banner and participant lanyards.', 'High', '2026-12-18', 4),
(3, 1, 3, 'Confirm Cloud Sponsor Deliverables', 'Collect sponsor logos, swag boxes, and mentor schedule.', 'High', '2026-12-10', 2),
(4, 1, 4, 'Coordinate Power Strips & Wi-Fi Mesh', 'Verify 120 power outlets and backup APs in Main Auditorium.', 'Medium', '2026-12-26', 1),
(5, 2, 1, 'Prepare Hands-On SQL Lab Dataset', 'Create normalized MySQL exercises and starter repo for attendees.', 'Medium', '2027-01-08', 3),
(6, 3, 2, 'Publish Event Recap Reel', 'Edit 60-second highlight video and upload to chapter socials.', 'Low', '2026-11-20', 4),
(7, 4, 5, 'Calibrate Arena Kill-Switch Relays', 'Test emergency RF cutoff switches before safety inspection.', 'Critical', '2027-01-15', 7);

INSERT INTO DUTY_ASSIGNMENT (assignment_id, duty_id, user_id, status, notes, updated_by) VALUES
(1, 1, 3, 'In Progress', 'Backend API live; running load tests.', 3),
(2, 2, 4, 'Completed', 'Sent PDF proofs to print vendor.', 4),
(3, 3, 6, 'Blocked', 'Waiting on final logo vector from sponsor.', 6),
(4, 4, 5, 'Pending', 'Scheduled walkthrough with facility office.', 1),
(5, 5, 5, 'In Progress', 'Schema draft ready for review.', 5),
(6, 6, 4, 'Completed', 'Published with 1.4k views.', 4),
(7, 7, 7, 'Pending', 'Ordered spare 24V relays.', 7);
