-- Server-verified fixed owner PIN. Only a peppered password hash is stored.
ALTER TABLE platform_admins ADD COLUMN pin_hash TEXT;
ALTER TABLE platform_admins ADD COLUMN pin_enabled_at TEXT;
