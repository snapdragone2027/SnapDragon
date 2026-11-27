-- Bind one-time TOTP consumption to the exact device challenge that authenticated it.
-- This prevents two concurrent logins using the same 30-second TOTP step.
ALTER TABLE platform_admin_mfa
  ADD COLUMN last_accepted_totp_challenge_id TEXT;
