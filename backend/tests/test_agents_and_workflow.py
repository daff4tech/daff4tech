import asyncio
from pathlib import Path


def test_full_11_agent_vertical_slice_e2e(client):
    """
    End-to-end test of the complete story-to-animation pipeline:
    User idea -> Creative Director -> Story Writer -> Script Breakdown ->
    Character Designer -> Storyboard -> Visuals -> FFmpeg 2.5D Animation ->
    eSpeak NG Voice Actor -> Procedural Sound Designer -> Editor + FFmpeg Render -> QC.
    """
    resp = client.post(
        "/api/projects",
        json={
            "title": "Starlight Lantern",
            "user_idea": "A small lantern keeper finds a glowing star fragment in an ancient sky forest.",
            "animation_style": "2D Stylized Cinematic",
            "target_duration_sec": 14,
            "aspect_ratio": "16:9",
            "resolution": "480p",
            "fps": 24,
            "hardware_mode": "local_low_resource",
            "require_stage_approvals": False,
        },
    )
    assert resp.status_code == 200
    pid = resp.json()["project"]["id"]

    from backend.app.orchestrator.engine import orchestrator

    final_wf = asyncio.run(orchestrator.run_pipeline_blocking(pid))
    assert final_wf["failed_count"] == 0, f"Stage errors: {[s for s in final_wf['stages'] if s['status']=='Failed']}"
    assert final_wf["completed_count"] == 11

    ws = client.get(f"/api/projects/{pid}").json()
    assert ws["story"] is not None
    assert len(ws["characters"]) >= 2
    assert len(ws["scenes"]) >= 3
    assert len(ws["shots"]) >= 3
    assert len(ws["timeline"]["video_tracks"]) >= 3
    assert len(ws["timeline"]["audio_tracks"]) >= 3
    assert len(ws["timeline"]["subtitle_tracks"]) >= 3

    # Verify character lock protection when re-running character_designer
    first_char = ws["characters"][0]
    orig_ref = first_char["reference_asset_id"]
    client.patch(f"/api/projects/{pid}/characters/{first_char['id']}", json={"approved": True, "locked": True})
    rerun = client.post(f"/api/projects/{pid}/stages/character_designer/retry")
    assert rerun.status_code == 200
    ws_after = client.get(f"/api/projects/{pid}").json()
    same_char = [c for c in ws_after["characters"] if c["id"] == first_char["id"]][0]
    assert same_char["reference_asset_id"] == orig_ref

    # Verify rendered MP4 & QC report
    renders = [a for a in ws["assets"] if a["asset_type"] == "render"]
    assert len(renders) >= 1
    mp4_path = Path(renders[0]["file_path"])
    assert mp4_path.exists()
    assert mp4_path.stat().st_size > 15_000
    assert renders[0]["duration_sec"] > 5.0

    # Download rendered MP4 over HTTP /media endpoint
    dl = client.get(renders[0]["url_path"])
    assert dl.status_code == 200
    assert len(dl.content) == mp4_path.stat().st_size

    # Verify QC output
    qc_stage = [s for s in final_wf["stages"] if s["stage_key"] == "quality_control"][0]
    assert qc_stage["output"]["passed"] is True
    assert qc_stage["output"]["score"] >= 70

    # Verify retry-from-stage resets downstream stages cleanly
    reset_wf = client.post(f"/api/projects/{pid}/stages/storyboard_artist/retry-from?auto_start=false").json()
    sb_st = [s for s in reset_wf["stages"] if s["stage_key"] == "storyboard_artist"][0]
    vis_st = [s for s in reset_wf["stages"] if s["stage_key"] == "visual_generator"][0]
    assert sb_st["status"] == "Ready"
    assert vis_st["status"] == "Pending"
