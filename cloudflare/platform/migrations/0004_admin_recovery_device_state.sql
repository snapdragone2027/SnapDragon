-- Device created during recovery must prove possession and re-enroll TOTP before trusted login.
ALTER TABLE platform_admin_devices
  ADD COLUMN recovery_pending INTEGER NOT NULL DEFAULT 0
  CHECK (recovery_pending IN (0, 1));
