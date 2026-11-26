#!/usr/bin/env python3
"""Offline compatibility checks for the legacy Pubnative config envelope.

The fixture is synthetic and validates the statically recovered contract only.
It is not a captured production payload and must never be used as live ad config.
"""
import unittest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_raw_payload(payload):
    require(isinstance(payload, dict), "root must be an object")
    require(isinstance(payload.get("_version"), str) and payload["_version"], "_version must be a non-empty string")
    root_config = payload.get("config")
    require(isinstance(root_config, dict), "config must be an object")
    mediation = root_config.get("mediation_config")
    ad_config = root_config.get("ad_config")
    require(isinstance(mediation, list) and mediation, "config.mediation_config must be a non-empty array")
    require(isinstance(ad_config, list), "config.ad_config must be an array")
    segment = payload.get("segment")
    require(isinstance(segment, dict), "segment must be an object")
    require(all(isinstance(v, int) and not isinstance(v, bool) for v in segment.values()), "segment values must be integers")

    for item in mediation:
        require(isinstance(item, dict), "mediation item must be an object")
        require(isinstance(item.get("name"), str), "mediation item.name must be a string")
        value = item.get("value")
        require(isinstance(value, dict), "mediation item.value must be an object")
        require(isinstance(value.get("config"), dict), "mediation item.value.config must be an object")

    for item in ad_config:
        require(isinstance(item, dict), "ad_config item must be an object")
        require(isinstance(item.get("name"), str) and item["name"], "ad_config item.name must be a non-empty string")
        value = item.get("value")
        require(isinstance(value, (str, bool, int)) or value is None, "ad_config value must be string, boolean, integer, or null")
        require(not isinstance(value, float), "ad_config floating-point values are not persisted by the observed writer")

    # Exact projection performed by o/ms8 before the mediation manager parses it.
    return {"_version": payload["_version"], "config": mediation, "segment": segment}


def validate_normalized_mediation(normalized):
    require(isinstance(normalized, dict), "normalized response must be an object")
    require(isinstance(normalized.get("_version"), str), "normalized _version must be a string")
    segment = normalized.get("segment")
    require(isinstance(segment, dict), "normalized segment must be an object")
    require(all(isinstance(v, int) and not isinstance(v, bool) for v in segment.values()), "normalized segment values must be integers")
    items = normalized.get("config")
    require(isinstance(items, list) and items, "normalized config must be a non-empty array")
    first = items[0]
    require(isinstance(first, dict), "first config item must be an object")
    value = first.get("value")
    require(isinstance(value, dict), "first config item.value must be an object")
    cfg = value.get("config")
    require(isinstance(cfg, dict), "first config item.value.config must be an object")
    networks, placements = cfg.get("networks"), cfg.get("placements")
    require(isinstance(networks, dict) and networks, "networks must be a non-empty object")
    require(isinstance(placements, dict) and placements, "placements must be a non-empty object")

    for code, network in networks.items():
        require(isinstance(code, str) and isinstance(network, dict), "network entries must map string codes to objects")
        require(isinstance(network.get("adapter"), str), f"network {code} adapter must be a string")
        params = network.get("params")
        if params is not None:
            require(isinstance(params, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in params.items()), f"network {code} params must be a string map")
        if network.get("timeout") is not None:
            require(isinstance(network["timeout"], int), f"network {code} timeout must be an integer")
        if network.get("crash_report") is not None:
            require(isinstance(network["crash_report"], bool), f"network {code} crash_report must be boolean")

    for placement_id, placement in placements.items():
        require(isinstance(placement_id, str) and isinstance(placement, dict), "placement entries must map string IDs to objects")
        if placement.get("ad_format_code") is not None:
            require(isinstance(placement["ad_format_code"], str), "ad_format_code must be a string")
        rules = placement.get("priority_rules")
        require(isinstance(rules, list), f"placement {placement_id} priority_rules must be an array")
        delivery = placement.get("delivery_rule")
        if delivery is not None:
            require(isinstance(delivery, dict), f"placement {placement_id} delivery_rule must be an object")
            for field in ("imp_cap_day", "imp_cap_hour", "pacing_cap_hour", "pacing_cap_minute"):
                if field in delivery:
                    require(isinstance(delivery[field], int), f"delivery_rule.{field} must be an integer")
            if "no_ads" in delivery:
                require(isinstance(delivery["no_ads"], bool), "delivery_rule.no_ads must be boolean")
            if "segment_ids" in delivery:
                require(isinstance(delivery["segment_ids"], list) and all(isinstance(x, int) for x in delivery["segment_ids"]), "delivery_rule.segment_ids must be an integer array")
        for rule in rules:
            require(isinstance(rule, dict), f"placement {placement_id} priority rule must be an object")
            code = rule.get("network_code")
            require(isinstance(code, str) and code in networks, f"placement {placement_id} references unknown network_code {code!r}")
            require(isinstance(rule.get("priority"), int), "priority must be an integer")
            require(isinstance(rule.get("expected_price"), (int, float)), "expected_price must be numeric")
            require(isinstance(rule.get("is_active", True), bool), "is_active must be boolean")
            if "segment_ids" in rule:
                require(isinstance(rule["segment_ids"], list) and all(isinstance(x, int) for x in rule["segment_ids"]), "priority_rule.segment_ids must be an integer array")
            if "params" in rule:
                require(isinstance(rule["params"], dict), "priority_rule.params must be an object")
    return True


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "_version": "fixture-v1",
            "segment": {"all": 0, "sample": 2},
            "config": {
                "ad_config": [{"name": "/sample/enable", "value": True}, {"name": "/sample/id", "value": "demo"}],
                "mediation_config": [{
                    "name": "android_ads_for_mediation_merge",
                    "value": {"status": "ok", "error_message": "", "config": {
                        "globals": {},
                        "networks": {"demo_network": {"adapter": "DemoAdapter", "params": {"app_id": "demo"}, "timeout": 3000, "crash_report": False}},
                        "placements": {"SPLASH": {
                            "ad_format_code": "video",
                            "delivery_rule": {"no_ads": False, "imp_cap_day": 0, "imp_cap_hour": 0, "pacing_cap_hour": 0, "pacing_cap_minute": 0, "segment_ids": []},
                            "priority_rules": [{"network_code": "demo_network", "priority": 1, "expected_price": 0.5, "is_active": True, "id": 1, "params": {}, "segment_ids": [], "type": "waterfall"}]
                        }},
                        "segment": {}, "version": "ignored-by-manager"
                    }}
                }]
            }
        }

    def test_both_root_branches_are_required(self):
        validate_raw_payload(self.payload)
        for key in ("ad_config", "mediation_config"):
            broken = {"_version": "v", "segment": {}, "config": dict(self.payload["config"])}
            del broken["config"][key]
            with self.assertRaises(ValueError):
                validate_raw_payload(broken)

    def test_delegate_projection_and_manager_contract(self):
        normalized = validate_raw_payload(self.payload)
        self.assertEqual(normalized["_version"], self.payload["_version"])
        self.assertEqual(normalized["config"], self.payload["config"]["mediation_config"])
        self.assertEqual(normalized["segment"], self.payload["segment"])
        validate_normalized_mediation(normalized)

    def test_unknown_network_reference_is_rejected(self):
        normalized = validate_raw_payload(self.payload)
        normalized["config"][0]["value"]["config"]["placements"]["SPLASH"]["priority_rules"][0]["network_code"] = "missing"
        with self.assertRaises(ValueError):
            validate_normalized_mediation(normalized)

    def test_empty_networks_or_placements_are_rejected(self):
        normalized = validate_raw_payload(self.payload)
        normalized["config"][0]["value"]["config"]["networks"] = {}
        with self.assertRaises(ValueError):
            validate_normalized_mediation(normalized)


if __name__ == "__main__":
    unittest.main(verbosity=2)
