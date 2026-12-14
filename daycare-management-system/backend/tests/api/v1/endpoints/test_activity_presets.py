# Activity Preset (quick-log) Endpoint Tests
# ============================================

from app.core.config import settings

BASE = f"{settings.API_V1_PREFIX}/activity-presets"


class TestActivityPresets:
    def test_defaults_seeded_on_first_list(self, client, auth_headers):
        r = client.get(f"{BASE}/", headers=auth_headers)
        assert r.status_code == 200
        labels = [p["label"] for p in r.json()]
        assert "Diaper (wet)" in labels and "Nap start" in labels and "Circle time" in labels
        assert len(labels) == len(set(labels))
        # Second call does not seed again
        assert len(client.get(f"{BASE}/", headers=auth_headers).json()) == len(labels)

    def test_staff_cannot_manage_presets(self, client, auth_headers):
        body = {"label": "Sunscreen", "activity_type": "outdoor", "activity_name": "Sunscreen applied"}
        assert client.post(f"{BASE}/", json=body, headers=auth_headers).status_code == 403

    def test_admin_adds_hides_and_restores(self, client, admin_headers):
        body = {"label": "Sunscreen", "activity_type": "outdoor", "activity_name": "Sunscreen applied", "sort_order": 99}
        created = client.post(f"{BASE}/", json=body, headers=admin_headers)
        assert created.status_code == 201, created.text
        pid = created.json()["id"]

        assert client.delete(f"{BASE}/{pid}", headers=admin_headers).status_code == 204
        active = [p["id"] for p in client.get(f"{BASE}/", headers=admin_headers).json()]
        assert pid not in active
        hidden = [p["id"] for p in client.get(f"{BASE}/", params={"include_inactive": True}, headers=admin_headers).json()]
        assert pid in hidden

        restored = client.put(f"{BASE}/{pid}", json={"is_active": True}, headers=admin_headers)
        assert restored.status_code == 200 and restored.json()["is_active"] is True

    def test_rejects_unknown_activity_type(self, client, admin_headers):
        body = {"label": "Bath", "activity_type": "bath", "activity_name": "Bath"}
        assert client.post(f"{BASE}/", json=body, headers=admin_headers).status_code == 422

    def test_one_tap_log_from_preset(self, client, auth_headers, test_child):
        preset = next(p for p in client.get(f"{BASE}/", headers=auth_headers).json() if p["label"] == "Diaper (wet)")
        r = client.post(f"{settings.API_V1_PREFIX}/activities/", headers=auth_headers, json={
            "child_id": str(test_child.id),
            "activity_type": preset["activity_type"],
            "activity_name": preset["activity_name"],
            "description": preset["description"],
        })
        assert r.status_code == 201, r.text
        assert r.json()["activity_name"] == "Diaper change"
