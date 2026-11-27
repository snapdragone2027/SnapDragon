#!/usr/bin/env bash
set -euo pipefail
apktool d -f base.apk -o apk_inventory >/dev/null
mkdir -p reports
{
  echo "=== PACKAGE / PERMISSIONS / COMPONENTS ==="
  grep -nE 'package=|uses-permission|activity|service|receiver|provider' apk_inventory/AndroidManifest.xml || true
  echo
  echo "=== UPDATE / BILLING / SUBSCRIPTION / PAYMENT REFERENCES ==="
  grep -RniE 'update|upgrade|billing|subscription|subscribe|purchase|payment|iap|play.billing|inapp|sku' apk_inventory/smali* apk_inventory/res 2>/dev/null | head -n 2500 || true
  echo
  echo "=== UPDATE / BILLING LIBRARIES ==="
  grep -RniE 'com.android.billingclient|BillingClient|InAppBilling|SubscriptionManager|Purchase' apk_inventory/smali* apk_inventory/AndroidManifest.xml 2>/dev/null | head -n 1000 || true
} > reports/customer-feature-inventory.txt
echo "Inventory written to reports/customer-feature-inventory.txt"
