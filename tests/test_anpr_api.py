"""Fast, model-free tests for the optional Indian ANPR adapter."""
import sqlite3
from pathlib import Path
from types import SimpleNamespace

from fastapi import BackgroundTasks, HTTPException
import pytest

from backend.app import anpr_api as anpr


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    db_path = tmp_path / "test.sqlite3"
    monkeypatch.setattr(anpr, "DB_PATH", db_path)
    monkeypatch.setattr(anpr, "ROOT", tmp_path)
    monkeypatch.setattr(anpr, "OUTPUT", tmp_path / "anpr")
    anpr.initialize_anpr_tables()
    with sqlite3.connect(db_path) as con:
        con.execute(
            "CREATE TABLE jobs (id TEXT PRIMARY KEY, filename TEXT, status TEXT, "
            "source_path TEXT, camera_id TEXT)"
        )
        con.execute(
            "CREATE TABLE cameras (id TEXT PRIMARY KEY, name TEXT, location TEXT)"
        )
        con.execute(
            "INSERT INTO cameras VALUES ('CAM-1', 'Gate', 'Test site')"
        )
        con.execute(
            "INSERT INTO cameras VALUES ('CAM-2', 'Parking', 'Test site')"
        )
        con.execute(
            "INSERT INTO jobs VALUES ('job1', 'one.mp4', 'completed', ?, 'CAM-1')",
            (str(tmp_path / "one.mp4"),),
        )
        con.execute(
            "INSERT INTO jobs VALUES ('job2', 'two.mp4', 'completed', ?, 'CAM-2')",
            (str(tmp_path / "two.mp4"),),
        )
    return tmp_path


def test_upstream_csv_normalizes_and_skips_invalid(tmp_path):
    path = tmp_path / "results.csv"
    path.write_text(
        "track_id,plate_text,valid_format,votes,confidence\n"
        "12, tn 09 ab 1234 ,1,4,0.83\n"
        "19,****,0,1,0.1\n",
        encoding="utf-8",
    )
    assert anpr.parse_upstream_csv(path) == [{
        "track_id": 12, "plate_text": "TN09AB1234", "valid_format": True,
        "votes": 4, "confidence": 0.83,
    }]


def test_existing_completed_video_and_exact_multi_camera_matches(isolated_db, monkeypatch):
    for name in ("one.mp4", "two.mp4"):
        (isolated_db / name).write_bytes(b"fake test source")

    fake_script = isolated_db / "anpr.py"
    fake_script.write_text("# fake external script\n")
    monkeypatch.setenv("VISIONNEX_ANPR_SCRIPT", str(fake_script))

    def fake_run(args, **kwargs):
        assert args[0]  # current Python executable
        assert args[args.index("--video") + 1].endswith(".mp4")
        assert kwargs["check"] is False
        Path(args[args.index("--csv") + 1]).write_text(
            "track_id,plate_text,valid_format,votes,confidence\n"
            "4,TN09AB1234,1,3,0.77\n",
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="OK", stderr="")

    monkeypatch.setattr(anpr.subprocess, "run", fake_run)

    for job_id in ("job1", "job2"):
        tasks = BackgroundTasks()
        result = anpr.start_job(job_id, tasks)
        assert result["status"] == "queued"
        assert len(tasks.tasks) == 1
        anpr.run_anpr(job_id, str(isolated_db / ("one.mp4" if job_id == "job1" else "two.mp4")))

    assert anpr.job_results("job1")["status"] == "completed"
    match = anpr.search_plates("tn 09 ab 1234", limit=100)
    assert match["plate_text"] == "TN09AB1234"
    assert len(match["items"]) == 2
    assert {p["camera_name"] for p in match["items"]} == {"Gate", "Parking"}
    assert all(p["votes"] == 3 for p in match["items"])


def test_missing_model_script_fails_only_anpr(isolated_db, monkeypatch):
    (isolated_db / "one.mp4").write_bytes(b"fake test source")
    monkeypatch.setenv("VISIONNEX_ANPR_SCRIPT", str(isolated_db / "missing_anpr.py"))
    tasks = BackgroundTasks()
    anpr.start_job("job1", tasks)
    anpr.run_anpr("job1", str(isolated_db / "one.mp4"))
    result = anpr.job_results("job1")
    assert result["status"] == "failed"
    assert "Clone" in result["error"]
    with sqlite3.connect(isolated_db / "test.sqlite3") as con:
        assert con.execute("SELECT status FROM jobs WHERE id='job1'").fetchone()[0] == "completed"


def test_cannot_run_before_video_is_complete(isolated_db):
    with sqlite3.connect(isolated_db / "test.sqlite3") as con:
        con.execute("UPDATE jobs SET status='queued' WHERE id='job1'")
    with pytest.raises(HTTPException) as exc:
        anpr.start_job("job1", BackgroundTasks())
    assert exc.value.status_code == 409
