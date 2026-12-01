-- Native admin control-center settings.
CREATE TABLE IF NOT EXISTS platform_app_settings (
  setting_key TEXT PRIMARY KEY,
  setting_value TEXT NOT NULL,
  updated_by TEXT REFERENCES platform_admins(admin_id) ON DELETE SET NULL,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
INSERT OR IGNORE INTO platform_app_settings (setting_key,setting_value) VALUES
  ('maintenance_mode','false'),
  ('maintenance_message','SnapDragon is temporarily under maintenance.'),
  ('ads_enabled','true'),
  ('allow_registration','true'),
  ('force_update','false');
