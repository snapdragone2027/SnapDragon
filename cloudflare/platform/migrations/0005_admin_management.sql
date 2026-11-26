-- SnapDragon application control plane: customer, device, campaign, message and release records.
-- Customer passwords are never stored in this control-plane schema.
CREATE TABLE IF NOT EXISTS platform_app_users (
  user_id TEXT PRIMARY KEY,
  email TEXT COLLATE NOCASE UNIQUE,
  display_name TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  last_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_platform_app_users_created ON platform_app_users(created_at DESC);
CREATE TABLE IF NOT EXISTS platform_devices (
  device_id TEXT PRIMARY KEY,
  user_id TEXT REFERENCES platform_app_users(user_id) ON DELETE SET NULL,
  device_key_hash TEXT NOT NULL UNIQUE,
  device_label TEXT,
  platform TEXT NOT NULL DEFAULT 'android',
  app_version TEXT,
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','blocked')),
  first_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  last_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_platform_devices_user ON platform_devices(user_id,last_seen_at DESC);
CREATE TABLE IF NOT EXISTS platform_ad_campaigns (
  campaign_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  message TEXT,
  placement TEXT NOT NULL DEFAULT 'home',
  target_url TEXT,
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','active','paused','archived')),
  starts_at TEXT,
  ends_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS platform_notifications (
  notification_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  audience TEXT NOT NULL DEFAULT 'all',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','scheduled','sent','cancelled')),
  scheduled_at TEXT,
  sent_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS platform_app_releases (
  release_id TEXT PRIMARY KEY,
  application_id TEXT NOT NULL CHECK (application_id IN ('com.snapdragon.client','com.snapdragon.admin')),
  version_name TEXT NOT NULL,
  version_code INTEGER NOT NULL CHECK (version_code > 0),
  apk_url TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256)=64),
  release_notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','withdrawn')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  published_at TEXT,
  UNIQUE(application_id,version_code)
);
