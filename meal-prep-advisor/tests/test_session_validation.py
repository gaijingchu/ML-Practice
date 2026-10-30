import io
import json

import pytest
from test_app import RECIPE, client  # noqa: F401

from app import main


@pytest.fixture
def sid(client):
    with main.db() as con:
        cur = con.execute(
            "INSERT INTO sessions (created_at, settings, request, recipes)"
            " VALUES (?, ?, ?, ?)",
            ["2026-10-29T12:00:00", "{}", "{}", json.dumps([RECIPE])],
        )
    return cur.lastrowid


@pytest.mark.parametrize("index", [-1, 1])
def test_invalid_recipe_index_leaves_session_unchanged(client, sid, index):
    response = client.post(f"/api/sessions/{sid}/choose", json={"index": index})
    assert response.status_code == 400
    assert client.get(f"/api/sessions/{sid}").json["chosen"] is None


def test_missing_sessions_do_not_create_uploads(client):
    assert client.get("/api/sessions/999").status_code == 404
    assert client.post("/api/sessions/999", json={"taste_first": 4}).status_code == 404
    assert client.post("/api/sessions/999/choose", json={"index": 0}).status_code == 404
    response = client.post(
        "/api/sessions/999/receipt",
        data={"receipt": (io.BytesIO(b"receipt"), "receipt.pdf")},
    )
    assert response.status_code == 404
    assert list(main.UPLOADS.iterdir()) == []


def test_receipt_paths_are_safe_and_unique(client, sid):
    paths = []
    for content in [b"first receipt", b"second receipt"]:
        response = client.post(
            f"/api/sessions/{sid}/receipt",
            data={"receipt": (io.BytesIO(content), "../../receipt.pdf")},
        )
        assert response.status_code == 200
        path = main.DATA / response.json["receipt_path"]
        assert path.parent == main.UPLOADS
        assert path.read_bytes() == content
        paths.append(path)
    assert paths[0] != paths[1]


def test_empty_session_update_is_rejected(client, sid):
    assert client.post(f"/api/sessions/{sid}", json={}).status_code == 400
