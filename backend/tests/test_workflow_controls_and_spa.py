def test_approval_gate_pause_cancel_and_spa_serving(client):
    # SPA root serves built frontend HTML cleanly
    root = client.get("/")
    assert root.status_code == 200
    assert "AI Animation Studio" in root.text

    # Health check
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True

    # Create project with stage approvals enabled
    pid = client.post(
        "/api/projects",
        json={
            "title": "Approval Gate Test",
            "user_idea": "A firefly guides lost paper planes home across a quiet valley.",
            "require_stage_approvals": True,
            "target_duration_sec": 12,
        },
    ).json()["project"]["id"]

    # Run creative_director (does not require approval) then story_writer (requires approval)
    r1 = client.post(f"/api/projects/{pid}/stages/creative_director/run")
    assert r1.status_code == 200
    r2 = client.post(f"/api/projects/{pid}/stages/story_writer/run")
    assert r2.status_code == 200
    sw = [s for s in r2.json()["stages"] if s["stage_key"] == "story_writer"][0]
    assert sw["status"] == "Requires Approval"

    # Approve stage and check transition back to Completed
    appr = client.post(
        f"/api/projects/{pid}/stages/story_writer/approve",
        json={"decision": "approved", "comment": "Looks great"},
    )
    assert appr.status_code == 200
    sw_after = [s for s in appr.json()["stages"] if s["stage_key"] == "story_writer"][0]
    assert sw_after["status"] == "Completed"

    # Test stage config edit & inline output edit
    cfg = client.patch(
        f"/api/projects/{pid}/stages/creative_director/config",
        json={"provider_id": "local_narrative_engine", "system_prompt": "Custom creative director prompt"},
    )
    assert cfg.status_code == 200
    cd = [s for s in cfg.json()["stages"] if s["stage_key"] == "creative_director"][0]
    assert cd["system_prompt"] == "Custom creative director prompt"

    # Test pause & cancel endpoints cleanly return workflow state
    p = client.post(f"/api/projects/{pid}/workflow/pause")
    assert p.status_code == 200
    c = client.post(f"/api/projects/{pid}/workflow/cancel")
    assert c.status_code == 200
