def test_hardware_detection_and_provider_security(client):
    hw = client.get("/api/hardware")
    assert hw.status_code == 200
    hw_data = hw.json()
    assert hw_data["cpu_cores"] >= 1
    assert hw_data["total_ram_gb"] > 0
    assert hw_data["available_ram_gb"] >= 0
    assert hw_data["ffmpeg_available"] is True
    assert hw_data["espeak_ng_available"] is True
    assert "local_low_resource" in hw_data["modes"]
    assert "recommended" in hw_data["modes"]["local_low_resource"]

    # Verify normalized provider fields consumed by React UI
    plist = client.get("/api/providers").json()["providers"]
    assert len(plist) >= 15
    assert all("license_summary" in p and "free_limit_note" in p and "api_key_masked" in p for p in plist)

    # Built-in offline providers should test OK
    for pid in ("local_narrative_engine", "local_canvas_illustrator", "ffmpeg_motion", "espeak_ng", "local_audio_synth", "script_timed_subtitles"):
        tr = client.post(f"/api/providers/{pid}/test")
        assert tr.status_code == 200, f"Failed on {pid}: {tr.text}"
        assert tr.json()["ok"] is True

    # Missing API key provider should report missing_key honestly
    gem_test = client.post("/api/providers/gemini_free/test")
    assert gem_test.status_code == 200
    assert gem_test.json()["ok"] is False
    assert gem_test.json()["status"] == "missing_key"

    # Saving secret key must NEVER leak raw secret in GET /api/providers
    secret_val = "AIzaSySecretDemoKey998877"
    upd = client.patch("/api/providers/gemini_free", json={"api_key": secret_val, "enabled": True})
    assert upd.status_code == 200
    prov_list = client.get("/api/providers").text
    assert secret_val not in prov_list
    assert "••••8877" in prov_list


def test_security_path_traversal_and_upload_validation(client):
    pid = client.post(
        "/api/projects",
        json={"title": "Security Check", "user_idea": "Short test story for security boundaries."},
    ).json()["project"]["id"]

    # Path traversal attempt must fail safely (404/403/400, never reading system files)
    trav = client.get(f"/media/{pid}/..%2F..%2Fetc%2Fpasswd")
    assert trav.status_code in {400, 403, 404}

    # Disallowed upload extension (.sh) must be rejected
    bad_up = client.post(
        f"/api/projects/{pid}/assets/upload",
        data={"asset_type": "image"},
        files={"file": ("exploit.sh", b"#!/bin/sh\necho pwned", "application/x-sh")},
    )
    assert bad_up.status_code == 400
