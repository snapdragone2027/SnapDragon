-- Additive campaign-schema reconciliation for environments still on the legacy table.
-- This is the existing pending migration for production; do not add a duplicate 0008.
-- Link-based media only. No R2 bucket, binding, upload route, or object storage.
-- starts_at and ends_at already exist in the live platform_ad_campaigns table,
-- so this migration preserves them rather than attempting duplicate ALTER TABLEs.
ALTER TABLE platform_ad_campaigns ADD COLUMN media_url TEXT;
ALTER TABLE platform_ad_campaigns ADD COLUMN ad_format TEXT NOT NULL DEFAULT 'banner'
  CHECK (ad_format IN ('banner', 'interstitial', 'native', 'video', 'notice'));
ALTER TABLE platform_ad_campaigns ADD COLUMN media_type TEXT
  CHECK (media_type IS NULL OR media_type IN ('image', 'video'));
ALTER TABLE platform_ad_campaigns ADD COLUMN priority INTEGER NOT NULL DEFAULT 0;
ALTER TABLE platform_ad_campaigns ADD COLUMN impressions INTEGER NOT NULL DEFAULT 0
  CHECK (impressions >= 0);
ALTER TABLE platform_ad_campaigns ADD COLUMN clicks INTEGER NOT NULL DEFAULT 0
  CHECK (clicks >= 0);
CREATE INDEX IF NOT EXISTS idx_platform_ad_campaigns_delivery
  ON platform_ad_campaigns(status, priority DESC, starts_at, ends_at);
