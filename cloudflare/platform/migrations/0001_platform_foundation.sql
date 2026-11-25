-- SnapDragon Cloud control-plane database.
-- This database is independent from the existing SnapDragon application database.
-- No administrator or application-user records are seeded here.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS platform_admins (
  admin_id TEXT PRIMARY KEY,
  email TEXT NOT NULL COLLATE NOCASE UNIQUE,
  password_hash TEXT NOT NULL,
  totp_secret_ciphertext TEXT,
  totp_enabled INTEGER NOT NULL DEFAULT 0 CHECK (totp_enabled IN (0, 1)),
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'active', 'suspended')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS platform_sessions (
  session_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  ip_fingerprint TEXT,
  user_agent_fingerprint TEXT
);

CREATE INDEX IF NOT EXISTS idx_platform_sessions_admin
  ON platform_sessions(admin_id, expires_at);
CREATE INDEX IF NOT EXISTS idx_platform_sessions_expiry
  ON platform_sessions(expires_at);

CREATE TABLE IF NOT EXISTS platform_audit_events (
  event_id TEXT PRIMARY KEY,
  actor_admin_id TEXT REFERENCES platform_admins(admin_id) ON DELETE SET NULL,
  action TEXT NOT NULL,
  resource_type TEXT NOT NULL,
  resource_id TEXT,
  outcome TEXT NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
  occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  metadata_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_platform_audit_time
  ON platform_audit_events(occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_platform_audit_actor
  ON platform_audit_events(actor_admin_id, occurred_at DESC);

-- Append-only audit log: application code cannot update or delete events.
CREATE TRIGGER IF NOT EXISTS platform_audit_no_update
BEFORE UPDATE ON platform_audit_events
BEGIN
  SELECT RAISE(ABORT, 'platform audit events are immutable');
END;

CREATE TRIGGER IF NOT EXISTS platform_audit_no_delete
BEFORE DELETE ON platform_audit_events
BEGIN
  SELECT RAISE(ABORT, 'platform audit events are immutable');
END;

CREATE TABLE IF NOT EXISTS platform_services (
  service_id TEXT PRIMARY KEY,
  service_name TEXT NOT NULL UNIQUE,
  service_kind TEXT NOT NULL CHECK (service_kind IN ('worker', 'static_site', 'external')),
  repository TEXT,
  branch_name TEXT,
  public_url TEXT,
  status TEXT NOT NULL DEFAULT 'unconfigured'
    CHECK (status IN ('unconfigured', 'configured', 'healthy', 'degraded', 'disabled')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS platform_deployments (
  deployment_id TEXT PRIMARY KEY,
  service_id TEXT NOT NULL REFERENCES platform_services(service_id),
  source_revision TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued', 'building', 'success', 'failed', 'rolled_back')),
  initiated_by TEXT REFERENCES platform_admins(admin_id) ON DELETE SET NULL,
  started_at TEXT,
  finished_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_platform_deployments_service
  ON platform_deployments(service_id, created_at DESC);
