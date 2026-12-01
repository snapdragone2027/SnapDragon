-- Track advertiser ownership and provenance for each managed ad campaign.
ALTER TABLE platform_ad_campaigns ADD COLUMN advertiser_name TEXT;
ALTER TABLE platform_ad_campaigns ADD COLUMN source_type TEXT NOT NULL DEFAULT 'first_party'
  CHECK (source_type IN ('first_party','third_party','network'));
ALTER TABLE platform_ad_campaigns ADD COLUMN provider_name TEXT;
ALTER TABLE platform_ad_campaigns ADD COLUMN campaign_ref TEXT;
