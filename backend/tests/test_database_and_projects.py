def test_project_crud_and_export_import(client):
    resp = client.post(
        "/api/projects",
        json={
            "title": "Lantern of the Sky Valley",
            "user_idea": "A young lantern-maker rescues a fallen star across misty floating bridges.",
            "animation_style": "2D Stylized Cinematic",
            "target_duration_sec": 18,
            "aspect_ratio": "16:9",
            "resolution": "480p",
            "fps": 24,
            "hardware_mode": "local_low_resource",
        },
    )
    assert resp.status_code == 200
    pid = resp.json()["project"]["id"]

    # Fetch workspace
    ws = client.get(f"/api/projects/{pid}").json()
    assert ws["project"]["title"] == "Lantern of the Sky Valley"
    assert len(ws["workflow"]["stages"]) == 11

    # Add character and verify lock flag
    c_resp = client.post(
        f"/api/projects/{pid}/characters",
        json={"name": "Alya", "role": "Protagonist", "color_palette": ["#0f172a", "#38bdf8", "#f59e0b"]},
    )
    assert c_resp.status_code == 200
    cid = c_resp.json()["character"]["id"]

    gen_ref = client.post(f"/api/projects/{pid}/characters/{cid}/generate-ref")
    assert gen_ref.status_code == 200
    assert gen_ref.json()["asset_id"]

    # Approve & lock character
    lock_resp = client.patch(f"/api/projects/{pid}/characters/{cid}", json={"approved": True, "locked": True})
    assert lock_resp.status_code == 200
    assert lock_resp.json()["character"]["locked"] == 1

    # Attempting forced-less regen should return 409 Conflict
    blocked = client.post(f"/api/projects/{pid}/characters/{cid}/generate-ref")
    assert blocked.status_code == 409

    # Scenes create + reorder
    s1 = client.post(f"/api/projects/{pid}/scenes", json={"title": "Intro", "duration_sec": 5.0}).json()["scene"]["id"]
    s2 = client.post(f"/api/projects/{pid}/scenes", json={"title": "Bridge", "duration_sec": 6.0}).json()["scene"]["id"]
    reord = client.post(f"/api/projects/{pid}/scenes/reorder", json={"scene_ids": [s2, s1]})
    assert reord.status_code == 200
    assert reord.json()["scenes"][0]["id"] == s2
    assert reord.json()["scenes"][0]["scene_code"] == "SC-01"

    # Export & re-import bundle
    bundle = client.get(f"/api/projects/{pid}/export").json()
    imp = client.post("/api/projects/import", json=bundle)
    assert imp.status_code == 200
    new_pid = imp.json()["project"]["id"]
    assert new_pid != pid
