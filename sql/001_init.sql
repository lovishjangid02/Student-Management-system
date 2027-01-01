-- EduPortal Supabase Postgres Migration (001_init.sql)
-- Execute this script in the Supabase SQL Editor before deploying.

CREATE TABLE IF NOT EXISTS students (
    roll INTEGER PRIMARY KEY CHECK (roll > 0),
    name TEXT NOT NULL,
    branch TEXT NOT NULL,
    phone BIGINT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS attendance (
    id BIGSERIAL PRIMARY KEY,
    att_date DATE NOT NULL,
    subject TEXT NOT NULL,
    roll INTEGER NOT NULL REFERENCES students(roll) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('present', 'absent', 'late')),
    UNIQUE (att_date, subject, roll)
);

CREATE TABLE IF NOT EXISTS results (
    id BIGSERIAL PRIMARY KEY,
    subject TEXT NOT NULL,
    roll INTEGER NOT NULL REFERENCES students(roll) ON DELETE CASCADE,
    marks INTEGER NOT NULL CHECK (marks >= 0 AND marks <= 100),
    UNIQUE (subject, roll)
);

CREATE TABLE IF NOT EXISTS admin_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL DEFAULT 'Administrator',
    role TEXT NOT NULL DEFAULT 'Academic Administrator',
    department TEXT NOT NULL DEFAULT 'Computer Science & Engineering',
    email TEXT NOT NULL DEFAULT '',
    join_date TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS admin_accounts (
    id TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS student_accounts (
    roll INTEGER PRIMARY KEY,
    password_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS pending_registrations (
    roll INTEGER PRIMARY KEY CHECK (roll > 0),
    name TEXT NOT NULL,
    branch TEXT NOT NULL,
    phone BIGINT NOT NULL,
    password_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS login_attempts (
    attempt_key TEXT PRIMARY KEY,
    failures INTEGER NOT NULL DEFAULT 0,
    locked_until DOUBLE PRECISION
);

-- Enable Row Level Security with NO public policies.
-- Client/anon access is completely blocked; only the server-side
-- SUPABASE_SECRET_KEY (service role) bypasses RLS.
ALTER TABLE students ENABLE ROW LEVEL SECURITY;
ALTER TABLE attendance ENABLE ROW LEVEL SECURITY;
ALTER TABLE results ENABLE ROW LEVEL SECURITY;
ALTER TABLE admin_profile ENABLE ROW LEVEL SECURITY;
ALTER TABLE admin_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_accounts ENABLE ROW LEVEL SECURITY;
ALTER TABLE pending_registrations ENABLE ROW LEVEL SECURITY;
ALTER TABLE login_attempts ENABLE ROW LEVEL SECURITY;
