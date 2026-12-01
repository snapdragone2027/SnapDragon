-- Align the customer release identifier with the actual SnapDragon package.
CREATE TABLE platform_app_releases_new (
  release_id TEXT PRIMARY KEY,
  application_id TEXT NOT NULL CHECK (application_id IN ('com.snapdragon.customer','com.snapdragon.admin')),
  version_name TEXT NOT NULL,
  version_code INTEGER NOT NULL CHECK (version_code > 0),
  apk_url TEXT NOT NULL,
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  release_notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','published','withdrawn')),
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  published_at TEXT,
  UNIQUE(application_id, version_code)
);
INSERT INTO platform_app_releases_new
  (release_id, application_id, version_name, version_code, apk_url, sha256, release_notes, status, created_at, published_at)
SELECT release_id,
       CASE WHEN application_id='com.snapdragon.client' THEN 'com.snapdragon.customer' ELSE application_id END,
       version_name, version_code, apk_url, sha256, release_notes, status, created_at, published_at
FROM platform_app_releases;
DROP TABLE platform_app_releases;
ALTER TABLE platform_app_releases_new RENAME TO platform_app_releases;
