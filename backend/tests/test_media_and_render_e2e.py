import time


def test_voice_preview_audio_gen_and_manual_render_preset(client):
    pid = client.post(
        "/api/projects",
        json={
            "title": "Vertical Clip Test",
            "user_idea": "A robot waters a glowing sprout on an orbital garden.",
            "target_duration_sec": 12,
            "aspect_ratio": "9:16",
            "resolution": "480p",
            "fps": 24,
        },
    ).json()["project"]["id"]

    # Voice preview test
    vp = client.post(
        f"/api/projects/{pid}/voice/preview",
        json={"text": "System check complete. Sprout is healthy.", "voice_id": "en+f3", "speed": 1.0, "pitch": 52},
    )
    assert vp.status_code == 200
    assert vp.json()["duration_sec"] > 1.0

    # Audio SFX generation test
    ag = client.post(
        f"/api/projects/{pid}/audio/generate",
        json={"prompt": "soft chime sparkle", "kind": "sfx", "mood": "warm", "duration_sec": 2.5},
    )
    assert ag.status_code == 200
    assert ag.json()["license"].startswith("CC0")

    # Run stages needed for manual render preset
    for st in ("creative_director", "story_writer", "script_breakdown", "character_designer", "storyboard_artist", "visual_generator", "animation_agent", "voice_actor", "sound_designer", "editor"):
        r = client.post(f"/api/projects/{pid}/stages/{st}/run")
        assert r.status_code == 200, f"Stage {st} failed: {r.text}"

    # Trigger explicit 9:16 vertical render job
    rnd = client.post(
        f"/api/projects/{pid}/render",
        json={"preset_name": "480p_9x16", "aspect_ratio": "9:16", "resolution": "480p", "fps": 24, "burn_subtitles": True},
    )
    assert rnd.status_code == 200
    job_id = rnd.json()["render_job"]["id"]

    # Poll until render finishes
    status = "running"
    for _ in range(40):
        jobs = client.get(f"/api/projects/{pid}/renders").json()["render_jobs"]
        j = [x for x in jobs if x["id"] == job_id][0]
        status = j["status"]
        if status in {"completed", "failed"}:
            assert status == "completed", f"Render failed: {j.get('error_message')}"
            assert j["output_asset_id"]
            break
        time.sleep(0.5)
    assert status == "completed"
