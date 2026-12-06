from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models import Organization, User
from scripts.seed_demo import DEMO_ORG_GSTIN, seed_demo_data


def _auth_headers_for(user: User) -> dict[str, str]:
    token = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )
    return {"Authorization": f"Bearer {token}"}


def test_empty_organization_analytics_returns_zeros(client: TestClient) -> None:
    resp = client.get("/api/v1/analytics/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert Decimal(data["total_invoice_value_processed"]) == Decimal("0")
    assert data["total_documents_processed"] == 0
    assert data["total_reconciliations"] == 0
    assert data["matched_transactions"] == 0
    assert data["review_required_transactions"] == 0
    assert Decimal(data["potential_discrepancy_value"]) == Decimal("0")
    assert data["pending_approvals"] == 0
    assert data["completed_approvals"] == 0
    assert all(bucket["count"] == 0 for bucket in data["outcome_distribution"])
    assert data["monthly_processing"] == []
    assert all(bucket["count"] == 0 for bucket in data["discrepancy_distribution"])


def test_seed_demo_data_idempotent_and_analytics_kpis(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    other_org, other_admin = test_org_and_admin

    first = seed_demo_data(db_session)
    assert first["created_reconciliations"] == 8

    second = seed_demo_data(db_session)
    assert second["created_reconciliations"] == 0

    demo_org = db_session.scalar(select(Organization).where(Organization.gstin == DEMO_ORG_GSTIN))
    assert demo_org is not None
    assert demo_org.id != other_org.id

    manager = db_session.scalar(select(User).where(User.email == "demo-manager@msme.in"))
    assert manager is not None
    assert manager.organization_id == demo_org.id

    resp = anon_client.get("/api/v1/analytics/overview", headers=_auth_headers_for(manager))
    assert resp.status_code == 200
    overview = resp.json()
    assert overview["total_reconciliations"] == 8
    assert overview["total_documents_processed"] >= 24
    assert overview["matched_transactions"] >= 1
    assert overview["review_required_transactions"] >= 1
    assert Decimal(overview["total_invoice_value_processed"]) > Decimal("0")
    assert Decimal(overview["potential_discrepancy_value"]) > Decimal("0")
    assert overview["pending_approvals"] >= 1
    assert overview["completed_approvals"] >= 1
    assert any(b["count"] > 0 for b in overview["outcome_distribution"])
    assert len(overview["monthly_processing"]) >= 1
    assert any(b["count"] > 0 for b in overview["discrepancy_distribution"])

    trends = anon_client.get("/api/v1/analytics/reconciliation-trends", headers=_auth_headers_for(manager))
    assert trends.status_code == 200
    assert len(trends.json()) >= 1

    disc_dist = anon_client.get(
        "/api/v1/analytics/discrepancy-distribution",
        headers=_auth_headers_for(manager),
    )
    assert disc_dist.status_code == 200
    assert len(disc_dist.json()) >= 1

    future = (date.today() + timedelta(days=30)).isoformat()
    filtered = anon_client.get(
        f"/api/v1/analytics/overview?start_date={future}",
        headers=_auth_headers_for(manager),
    )
    assert filtered.status_code == 200
    assert filtered.json()["total_reconciliations"] == 0

    # Tenant isolation: separate organization sees zero demo records
    isolated = anon_client.get("/api/v1/analytics/overview", headers=_auth_headers_for(other_admin))
    assert isolated.status_code == 200
    assert isolated.json()["total_reconciliations"] == 0


def test_supplier_intelligence_and_detail_with_isolation(
    anon_client: TestClient,
    db_session: Session,
    test_org_and_admin: tuple[Organization, User],
) -> None:
    _, other_admin = test_org_and_admin
    seed_demo_data(db_session)
    manager = db_session.scalar(select(User).where(User.email == "demo-manager@msme.in"))
    assert manager is not None

    for sort_by in ("value", "discrepancies", "pending", "recent"):
        resp = anon_client.get(
            f"/api/v1/suppliers/intelligence?sort_by={sort_by}",
            headers=_auth_headers_for(manager),
        )
        assert resp.status_code == 200
        items = resp.json()
        assert len(items) == 5

    items = anon_client.get(
        "/api/v1/suppliers/intelligence?sort_by=value",
        headers=_auth_headers_for(manager),
    ).json()
    single_tx_suppliers = [s for s in items if s["invoices_processed"] < 2]
    multi_tx_suppliers = [s for s in items if s["invoices_processed"] >= 2]
    assert all(s["risk_indicator"]["level"] == "INSUFFICIENT_DATA" for s in single_tx_suppliers)
    assert all(
        s["risk_indicator"]["level"] in {"LOW", "ELEVATED", "HIGH"} for s in multi_tx_suppliers
    )

    first_key = items[0]["supplier_key"]
    detail_resp = anon_client.get(
        f"/api/v1/suppliers/{first_key}/analytics",
        headers=_auth_headers_for(manager),
    )
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["summary"]["supplier_key"] == first_key
    assert len(detail["transactions"]) >= 1

    # Cross-org isolation on supplier intelligence & detail
    other_list = anon_client.get(
        "/api/v1/suppliers/intelligence",
        headers=_auth_headers_for(other_admin),
    )
    assert other_list.status_code == 200
    assert other_list.json() == []

    other_detail = anon_client.get(
        f"/api/v1/suppliers/{first_key}/analytics",
        headers=_auth_headers_for(other_admin),
    )
    assert other_detail.status_code == 404


def test_approval_queue_filters_and_rbac_enforcement(
    anon_client: TestClient,
    db_session: Session,
) -> None:
    seed_demo_data(db_session)
    manager = db_session.scalar(select(User).where(User.email == "demo-manager@msme.in"))
    accountant = db_session.scalar(select(User).where(User.email == "demo-accountant@msme.in"))
    viewer = db_session.scalar(select(User).where(User.email == "demo-viewer@msme.in"))
    assert manager is not None and accountant is not None and viewer is not None

    queue_resp = anon_client.get("/api/v1/approvals/queue", headers=_auth_headers_for(manager))
    assert queue_resp.status_code == 200
    queue = queue_resp.json()
    assert len(queue) == 8

    pending_resp = anon_client.get("/api/v1/approvals/pending", headers=_auth_headers_for(manager))
    assert pending_resp.status_code == 200
    pending = pending_resp.json()
    assert len(pending) >= 1
    assert all(item["decision"] == "pending" for item in pending)

    supplier_term = next((item["supplier_name"] for item in queue if item.get("supplier_name")), "")
    assert supplier_term
    search_resp = anon_client.get(
        f"/api/v1/approvals/queue?search={supplier_term[:8]}",
        headers=_auth_headers_for(manager),
    )
    assert search_resp.status_code == 200
    assert len(search_resp.json()) >= 1

    target_id = pending[0]["id"]

    # VIEWER and ACCOUNTANT cannot approve/reject
    for restricted_user in (viewer, accountant):
        deny = anon_client.post(
            f"/api/v1/approvals/{target_id}/decision",
            json={"decision": "approved", "notes": "Unauthorized attempt"},
            headers=_auth_headers_for(restricted_user),
        )
        assert deny.status_code == 403

    # FINANCE_MANAGER can approve
    ok = anon_client.post(
        f"/api/v1/approvals/{target_id}/decision",
        json={"decision": "approved", "notes": "Verified with GRN and PO."},
        headers=_auth_headers_for(manager),
    )
    assert ok.status_code == 200
    assert ok.json()["decision"] == "approved"
