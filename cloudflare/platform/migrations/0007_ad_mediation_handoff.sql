-- SnapDragon-owned, provider-neutral ad mediation handoff.
-- Disabled by default until the publisher account and SDK integration are supplied.
CREATE TABLE IF NOT EXISTS platform_ad_mediation_config (
  config_key TEXT PRIMARY KEY CHECK (config_key='default'),
  config_json TEXT NOT NULL CHECK (json_valid(config_json)),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
INSERT OR IGNORE INTO platform_ad_mediation_config(config_key,config_json)
VALUES('default','{"schema_version":1,"enabled":false,"provider":null,"app_id":null,"placements":{},"consent_required":true}');
