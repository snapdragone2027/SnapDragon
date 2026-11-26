# Reference 2 — Mediation Config Contract (Static APK Evidence)

## Status and scope

This contract is reconstructed from the original APK's available JADX output. The extraction workflow completed successfully on 2026-11-26 (run `45815393032`, artifact `15116515055`). JADX itself exits non-zero and reports partial decompilation; this is strong static schema evidence, not a captured production response and not proof that every code path executes at runtime.

No SDK, endpoint, manifest entry, protected feature, or app behavior was changed by this audit.

## Confirmed mediation response envelope

The mediation delegate (`o/ms8.java`) receives a JSON document and constructs the string passed to `PubnativeConfigManager.processConfigDownloadResponse` with:

- `_version` copied from the root `_version`.
- `config` copied from root `config.mediation_config`.
- `segment` copied from root `segment`.

The manager parses that normalized document as `SnaptubePubnativeConfigAPIResponseModel`:

- `_version: string`
- `config: ModelItem[]`
- `segment: map<string, integer>`
- Each `ModelItem`: `name: string`, `value: PubnativeConfigAPIResponseModel`.
- `ModelItem.value`: `status: string`, `error_message: string`, `config: PubnativeConfigModel`.
- `PubnativeConfigModel`: `globals: map<string, object>`, `networks: map<string, PubnativeNetworkModel>`, `placements: map<string, PubnativePlacementModel>`, `segment: map<string, integer>`, `version: string`.

The manager uses the first item in `config`, reads `config[0].value.config`, rejects an empty/missing network or placement map, then overwrites that config object's `version` and `segment` with the outer `_version` and `segment` before caching it. Do not assume additional config list items are consumed.

## Confirmed nested fields

### Network (`PubnativeNetworkModel`)

- `adapter: string`
- `crash_report: boolean | null`
- `params: map<string, string>`
- `timeout: integer | null`

### Placement (`PubnativePlacementModel`)

- `ad_format_code: string`
- `delivery_rule: PubnativeDeliveryRuleModel`
- `priority_rules: PubnativePriorityRuleModel[]`

### Priority rule (`PubnativePriorityRuleModel`)

- `expected_price: number`
- `id: integer`
- `is_active: boolean` (class default is true)
- `network_code: string`
- `params: map<string, object>`
- `priority: integer`
- `segment_ids: integer[]`
- `type: string`

The app's placement consumer resolves each rule's `network_code` against the top-level `networks` map and reads the network's `adapter` and `params`, plus the rule's `is_active`, `expected_price`, and `priority`. Preserve the relationship and ordering semantics; do not flatten these objects.

### Delivery rule (`PubnativeDeliveryRuleModel`)

- `imp_cap_day: integer`
- `imp_cap_hour: integer`
- `no_ads: boolean`
- `pacing_cap_hour: integer`
- `pacing_cap_minute: integer`
- `segment_ids: integer[]`

## Important second consumer of the same downloaded root document

The same raw response is also written through `o/qs7.w(...)` to the online-config preferences namespace `PubnativeAdModel.PREF_NAME`. For this namespace it extracts root `config.ad_config` (not `mediation_config`) and stores each entry using its `name` and `value`.

Therefore the downloaded root payload has two independently consumed branches:

1. `config.mediation_config` — Pubnative mediation config.
2. `config.ad_config` — app online-config preference values.

A replacement endpoint must preserve both branches and the shared root `_version`; returning only the mediation branch is not compatible with the observed writer path.

## Default source observed in the APK

`PubnativeConfigManager.getDefaultConfigUrl()` and the online-config defaults table both contain:

`https://config.ad.falconnet.app/v2/config?configName=android_ads_for_mediation_merge.json`

This is a legacy source URL observed in static code. It is not evidence that the endpoint is currently reachable, that a current payload matches this contract, or that SnapDragon is authorized to reuse it.

## Safe integration gate — not yet passed

Do not redirect the legacy URL or point the APK at the SnapDragon Worker until all of the following are available:

1. An authorized, representative source payload (including both `ad_config` and `mediation_config`).
2. Contract tests for the raw root response, the normalized mediation response, and the online-config preference extraction.
3. Validation that the first mediation item contains non-empty `networks` and `placements`, and every placement rule's `network_code` resolves to a network.
4. Compatibility tests for delivery caps, pacing, segments, active flags, priorities, expected-price sorting, and adapter parameters.
5. Runtime smoke tests proving existing ad placements still behave correctly without changing the six protected video/search/extractor, link-rule, availability, signature, and notification/update/favorites feature groups.

The existing SnapDragon Cloud campaign feed is a separate product API; it is not a Pubnative mediation-config endpoint. Do not route one to the other.

## Evidence files

The extraction artifact contains the decompiled model classes under `classes/sources/net/pubnative/mediation/config/model/`, `PubnativeConfigManager.java`, `o/ms8.java`, `o/qs7.java`, and `o/zl1.java`. The extraction README records the JADX partial-output limitation.
