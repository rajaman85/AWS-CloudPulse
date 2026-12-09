"""Tests for Cost Explorer and Budgets services."""


class _FakeCostExplorer:
    def get_cost_and_usage(self, **kwargs):
        if kwargs.get("GroupBy"):
            key = kwargs["GroupBy"][0]["Key"]
            return {
                "ResultsByTime": [
                    {
                        "TimePeriod": kwargs["TimePeriod"],
                        "Groups": [
                            {
                                "Keys": ["Amazon Elastic Compute Cloud" if key == "SERVICE" else "ap-south-1"],
                                "Metrics": {"UnblendedCost": {"Amount": "1.25", "Unit": "USD"}},
                            }
                        ],
                    }
                ]
            }
        return {
            "ResultsByTime": [
                {
                    "TimePeriod": kwargs["TimePeriod"],
                    "Total": {"UnblendedCost": {"Amount": "1.25", "Unit": "USD"}},
                }
            ]
        }


def test_cost_explorer_and_cache(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.services.cost_explorer_service.get_aws_client", lambda *_a, **_kw: _FakeCostExplorer())

    first = client.get("/api/costs/analysis?granularity=MONTHLY", headers=auth_headers)
    assert first.status_code == 200
    assert first.json()["status"] == "ok"
    assert first.json()["data_origin"] == "aws_live"
    assert first.json()["by_service"][0]["amount"] == 1.25

    second = client.get("/api/costs/analysis?granularity=MONTHLY", headers=auth_headers)
    assert second.status_code == 200
    assert second.json()["data_origin"] == "aws_cached"


def test_budgets_notice_present_even_when_unavailable(client, auth_headers):
    resp = client.get("/api/budgets", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "alerting only" in data["important_notice"].lower()
    assert data["configured_target_budget_usd"] == 5.0
