from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.main import app
from app.models import Base


@pytest.fixture()
def api_client(tmp_path: Path) -> Generator[TestClient, None, None]:
    db_path = tmp_path / "phase5_auth.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def _signup(
    client: TestClient,
    email: str,
    org_name: str,
    password: str = "StrongPass#2026",
):
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Owner User",
            "org_name": org_name,
            "email": email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_signup_login_duplicate_and_me(api_client: TestClient) -> None:
    r = _signup(api_client, "admin@acme.example.com", "Acme Corp")
    body = r.json()
    assert body["me"]["role"] == "admin"
    assert "cg_refresh_token" in r.cookies

    dup = api_client.post(
        "/api/v1/auth/signup",
        json={
            "full_name": "Dup",
            "org_name": "Acme 2",
            "email": "ADMIN@acme.example.com",
            "password": "StrongPass#2026",
        },
    )
    assert dup.status_code == 409

    bad_login = api_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@acme.example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    me = api_client.get("/api/v1/auth/me", headers=_hdr(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "admin@acme.example.com"


def test_refresh_rotation_reuse_detection_and_logout(api_client: TestClient) -> None:
    signup_resp = _signup(api_client, "rot@acme.example.com", "Rotation Org")
    old_cookie = signup_resp.cookies.get("cg_refresh_token")
    assert old_cookie

    rot1 = api_client.post("/api/v1/auth/refresh", cookies={"cg_refresh_token": old_cookie})
    assert rot1.status_code == 200
    new_cookie = rot1.cookies.get("cg_refresh_token")
    assert new_cookie and new_cookie != old_cookie

    # Reusing the OLD revoked token triggers family revocation (401)
    reuse = api_client.post("/api/v1/auth/refresh", cookies={"cg_refresh_token": old_cookie})
    assert reuse.status_code == 401
    assert "reuse" in reuse.json()["error"]["message"].lower()

    # The NEW cookie in the same family is now also revoked
    after_reuse = api_client.post(
        "/api/v1/auth/refresh", cookies={"cg_refresh_token": new_cookie}
    )
    assert after_reuse.status_code == 401

    # Fresh login + logout revokes cookie cleanly
    login_resp = api_client.post(
        "/api/v1/auth/login",
        json={"email": "rot@acme.example.com", "password": "StrongPass#2026"},
    )
    assert login_resp.status_code == 200
    c2 = login_resp.cookies.get("cg_refresh_token")
    out = api_client.post("/api/v1/auth/logout", cookies={"cg_refresh_token": c2})
    assert out.status_code == 200
    r_after = api_client.post("/api/v1/auth/refresh", cookies={"cg_refresh_token": c2})
    assert r_after.status_code == 401


def test_rbac_members_last_admin_guard_and_audit_logs(api_client: TestClient) -> None:
    admin_resp = _signup(api_client, "boss@org1.example.com", "Org One").json()
    admin_hdr = _hdr(admin_resp["access_token"])

    members = api_client.get("/api/v1/org/members", headers=admin_hdr).json()
    assert len(members) == 1
    admin_member_id = members[0]["id"]
    demote_self = api_client.patch(
        f"/api/v1/org/members/{admin_member_id}",
        json={"role": "viewer"},
        headers=admin_hdr,
    )
    assert demote_self.status_code == 409

    fm_resp = api_client.post(
        "/api/v1/org/members",
        json={
            "email": "fm@org1.example.com",
            "full_name": "Finance Lead",
            "role": "finance_manager",
            "temporary_password": "TempPassword#1",
        },
        headers=admin_hdr,
    )
    assert fm_resp.status_code == 201

    viewer_resp = api_client.post(
        "/api/v1/org/members",
        json={
            "email": "view@org1.example.com",
            "full_name": "Read Only",
            "role": "viewer",
            "temporary_password": "TempPassword#2",
        },
        headers=admin_hdr,
    )
    assert viewer_resp.status_code == 201

    fm_tok = api_client.post(
        "/api/v1/auth/login",
        json={"email": "fm@org1.example.com", "password": "TempPassword#1"},
    ).json()["access_token"]
    viewer_tok = api_client.post(
        "/api/v1/auth/login",
        json={"email": "view@org1.example.com", "password": "TempPassword#2"},
    ).json()["access_token"]

    # RBAC denials
    assert (
        api_client.patch(
            "/api/v1/org", json={"name": "Nope"}, headers=_hdr(fm_tok)
        ).status_code
        == 403
    )
    assert api_client.get("/api/v1/audit-logs", headers=_hdr(fm_tok)).status_code == 403
    assert api_client.get("/api/v1/org/members", headers=_hdr(viewer_tok)).status_code == 403
    assert (
        api_client.post(
            "/api/v1/teams", json={"name": "Blocked"}, headers=_hdr(viewer_tok)
        ).status_code
        == 403
    )

    # Finance Manager CAN create teams & projects
    team = api_client.post("/api/v1/teams", json={"name": "Platform"}, headers=_hdr(fm_tok))
    assert team.status_code == 201
    proj = api_client.post(
        "/api/v1/projects",
        json={"name": "Core API", "team_id": team.json()["id"], "environment": "prod"},
        headers=_hdr(fm_tok),
    )
    assert proj.status_code == 201

    # Viewer CAN read teams & projects
    assert len(api_client.get("/api/v1/teams", headers=_hdr(viewer_tok)).json()) == 1
    assert len(api_client.get("/api/v1/projects", headers=_hdr(viewer_tok)).json()) == 1

    # Audit logs recorded for admin
    logs = api_client.get("/api/v1/audit-logs", headers=admin_hdr)
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()}
    assert {
        "auth.signup",
        "org.member_added",
        "team.created",
        "project.created",
    }.issubset(actions)


def test_cross_tenant_isolation(api_client: TestClient) -> None:
    tok_a = _signup(api_client, "a@tenanta.example.com", "Tenant A").json()["access_token"]
    tok_b = _signup(api_client, "b@tenantb.example.com", "Tenant B").json()["access_token"]

    team_b = api_client.post(
        "/api/v1/teams", json={"name": "Secret Team B"}, headers=_hdr(tok_b)
    ).json()
    member_b = api_client.get("/api/v1/org/members", headers=_hdr(tok_b)).json()[0]

    assert api_client.get("/api/v1/teams", headers=_hdr(tok_a)).json() == []
    r_patch = api_client.patch(
        f"/api/v1/teams/{team_b['id']}", json={"name": "Hacked"}, headers=_hdr(tok_a)
    )
    assert r_patch.status_code == 404
    r_del = api_client.delete(f"/api/v1/teams/{team_b['id']}", headers=_hdr(tok_a))
    assert r_del.status_code == 404
    r_mem = api_client.patch(
        f"/api/v1/org/members/{member_b['id']}",
        json={"role": "viewer"},
        headers=_hdr(tok_a),
    )
    assert r_mem.status_code == 404
    r_proj = api_client.post(
        "/api/v1/projects",
        json={"name": "Cross", "team_id": team_b["id"]},
        headers=_hdr(tok_a),
    )
    assert r_proj.status_code == 404
