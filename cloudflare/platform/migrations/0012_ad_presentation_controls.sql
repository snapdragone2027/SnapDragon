-- Per-campaign presentation controls for first-party ads.
ALTER TABLE platform_ad_campaigns ADD COLUMN width_dp INTEGER NOT NULL DEFAULT 0 CHECK (width_dp BETWEEN 0 AND 2000);
ALTER TABLE platform_ad_campaigns ADD COLUMN height_dp INTEGER NOT NULL DEFAULT 0 CHECK (height_dp BETWEEN 0 AND 2000);
ALTER TABLE platform_ad_campaigns ADD COLUMN close_delay_seconds INTEGER NOT NULL DEFAULT 0 CHECK (close_delay_seconds BETWEEN 0 AND 30);
