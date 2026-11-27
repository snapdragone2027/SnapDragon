-- Device-bound administrator authentication foundation.
-- Existing platform_sessions remain untouched for a staged, reversible migration.
-- New endpoints must be enabled only after Argon2id compatibility, device enrollment,
-- MFA enrollment, and refresh-token replay tests are complete.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS platform_admin_devices (
  device_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  device_label TEXT NOT NULL CHECK (length(device_label) BETWEEN 1 AND 120),
  public_key BLOB NOT NULL CHECK (length(public_key) BETWEEN 32 AND 512),
  key_algorithm TEXT NOT NULL CHECK (key_algorithm IN ('Ed25519', 'P-256')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  last_seen_at TEXT,
  revoked_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_devices_active
  ON platform_admin_devices(admin_id, created_at DESC) WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS platform_admin_mfa (
  admin_id TEXT PRIMARY KEY REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  totp_secret_ciphertext BLOB,
  totp_enabled_at TEXT,
  last_accepted_totp_step INTEGER,
  pending_totp_secret_ciphertext BLOB,
  pending_totp_expires_at TEXT,
  webauthn_required INTEGER NOT NULL DEFAULT 0 CHECK (webauthn_required IN (0, 1)),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  CHECK ((totp_enabled_at IS NULL AND totp_secret_ciphertext IS NULL)
      OR (totp_enabled_at IS NOT NULL AND totp_secret_ciphertext IS NOT NULL)),
  CHECK ((pending_totp_secret_ciphertext IS NULL AND pending_totp_expires_at IS NULL)
      OR (pending_totp_secret_ciphertext IS NOT NULL AND pending_totp_expires_at IS NOT NULL)),
  CHECK (pending_totp_secret_ciphertext IS NULL OR totp_enabled_at IS NULL)
);

CREATE TABLE IF NOT EXISTS platform_admin_recovery_codes (
  recovery_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  code_hash BLOB NOT NULL UNIQUE CHECK (length(code_hash) = 32),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  used_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_recovery_unused
  ON platform_admin_recovery_codes(admin_id) WHERE used_at IS NULL;

CREATE TABLE IF NOT EXISTS platform_admin_challenges (
  challenge_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  device_id TEXT NOT NULL REFERENCES platform_admin_devices(device_id) ON DELETE CASCADE,
  nonce_hash BLOB NOT NULL UNIQUE CHECK (length(nonce_hash) = 32),
  purpose TEXT NOT NULL CHECK (purpose IN ('login', 'refresh', 'sensitive_action', 'initial_enrollment')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  consumed_at TEXT,
  CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_challenges_expiry
  ON platform_admin_challenges(expires_at);

CREATE TABLE IF NOT EXISTS platform_admin_refresh_sessions (
  session_id TEXT PRIMARY KEY,
  admin_id TEXT NOT NULL REFERENCES platform_admins(admin_id) ON DELETE CASCADE,
  device_id TEXT NOT NULL REFERENCES platform_admin_devices(device_id),
  refresh_token_hash BLOB NOT NULL UNIQUE CHECK (length(refresh_token_hash) = 32),
  family_id TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  last_used_at TEXT,
  revoked_at TEXT,
  replaced_by_session_id TEXT REFERENCES platform_admin_refresh_sessions(session_id),
  CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_refresh_live
  ON platform_admin_refresh_sessions(admin_id, expires_at) WHERE revoked_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_platform_admin_refresh_family
  ON platform_admin_refresh_sessions(family_id);

CREATE TABLE IF NOT EXISTS platform_admin_access_tokens (
  token_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL REFERENCES platform_admin_refresh_sessions(session_id) ON DELETE CASCADE,
  token_hash BLOB NOT NULL UNIQUE CHECK (length(token_hash) = 32),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
  expires_at TEXT NOT NULL,
  CHECK (expires_at > created_at)
);
CREATE INDEX IF NOT EXISTS idx_platform_admin_access_live
  ON platform_admin_access_tokens(session_id, expires_at);

-- Keep security events in the existing immutable platform_audit_events ledger.
