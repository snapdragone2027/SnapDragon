# SnapDragon Protobuf Patcher v13 — schema-aware build

## Scope

This tool rewrites the host in six SnapTube tab-response Protobuf assets. The original APK and original analysis archive are inputs only; this package never edits either source artifact.

## Verified source artifact

- APK: `Click_me_to_install_SnapTube_tube_snaptubecom.apk`
- Package/version: `com.snaptube.premium` / `7.65.1.76571501`
- Size: `30,409,307` bytes
- SHA-256: `4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb`

The six asset files extracted from the APK matched the corresponding `output/apktool/assets/` and `output/apk-extracted/assets/` entries in `snaptube-semantic-analysis-12.zip` byte-for-byte.

## Actual Protobuf structure discovered

- Root message: repeated field `1` (length-delimited `TabItem` message).
- `TabItem` field `1`: label string.
- `TabItem` field `2`: `intent://snaptubeapp.com/...` URI string.
- The host is embedded inside the URI string, not stored as a standalone Protobuf payload.

The v13 asset patcher follows only this known schema path and replaces the host only when the URI begins with `intent://snaptubeapp.com/`. It recalculates the nested URI length and the enclosing TabItem length prefixes. All other fields retain their original raw wire bytes.

## Real asset results

| Asset | Original bytes | Original SHA-256 | URI fields |
|---|---:|---|---:|
| group1_tab_response_search | 901 | `4656aee6f6aab54683a3015cae3b1378a2adbf7ac075d94d533a3da9963dfc55` | 7 |
| group2_tab_response_search | 901 | `d1144feb4bcef0c43f2c36776f8f59da845262643febc9162ca6d6734bd800da` | 7 |
| fbvideodown_tab_response_search | 901 | `9d2e5ed3537dfe40ba3101cec5e8b4057c8486fcc861b6177eeae0204c4b0b8b` | 7 |
| in_tab_response_search | 772 | `158e8af0950fa5a66899261d186c3baf0679b262afe5a1400151773241ca8b8a` | 6 |
| sssgram_tab_response_search | 901 | `9776632aaeef4b24971a20821f303fcafd31a7ec2789d5b6ee6438caa40ea959` | 7 |
| ssstik_tab_response_search | 901 | `90e93c468b55e8de84851e50f438fb12c6b54b6af5e88cf032e7034ae33a5f9e` | 7 |

Total exact URI host replacements: **41**.

## Validation

- Parser/transaction suite: 31 tests passed.
- Real-asset integration: 6/6 assets patched in a temporary directory; all 41 expected URI hosts replaced; output Protobuf messages parsed; no old host remained.
- Source APK SHA-256 rechecked after test and unchanged.
- No production asset, APK, GitHub repository, or release was modified.

Run unit tests:

```bash
python -m unittest -v test_patch_tab_response_v13.py
```

Run real-asset integration test:

```bash
python verify_real_assets.py /path/to/Click_me_to_install_SnapTube_tube_snaptubecom.apk
```

## Important distinction

The generic `patch_bytes()` helper is retained for wire-format parser tests. The production CLI uses `patch_asset_bytes()`, the schema-aware routine described above. The output is a wire-format-preserving targeted rewrite, not a schema-generated serialization of the entire message.

## Build integration

The repository build script runs the 31-test unit suite immediately after a fresh Apktool decode, applies the schema-aware patch to only the six allowlisted files in the decoded assets directory, and verifies the resulting Protobuf messages and exact 41 URI host replacements. The transaction lock is kept beside the decoded assets directory, not inside APK assets, so it is not packaged into the APK.

The original APK is an input only. The source APK and repository base assets are not rewritten.
