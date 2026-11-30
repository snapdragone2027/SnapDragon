-- RECONSTRUCTED migration.
-- Rebuilt from live D1 sqlite_master because the original file was missing from GitHub.
-- Contains the live admin service/deployment and initial campaign table definitions.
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
CREATE TABLE IF NOT EXISTS platform_ad_campaigns (
  campaign_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  message TEXT,
  placement TEXT NOT NULL DEFAULT 'home',
  target_url TEXT,
  status TEXT NOT NULL DEFAULT 'draft'
    CHECK (status IN ('draft', 'active', 'paused', 'archived')),
  starts_at TEXT,
  ends_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
