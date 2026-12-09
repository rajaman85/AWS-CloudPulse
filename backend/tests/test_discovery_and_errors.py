"""Tests verifying discovery distinguishes empty results from AWS API failures."""

from datetime import datetime, timezone
from botocore.exceptions import ClientError, NoCredentialsError


class _FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **_kwargs):
        return self._pages


class _FakeEc2:
    def __init__(self, instances=None, volumes=None, snapshots=None):
        self._instances = instances or []
        self._volumes = volumes or []
        self._snapshots = snapshots or []

    def get_paginator(self, op_name):
        if op_name == "describe_instances":
            return _FakePaginator([{"Reservations": [{"Instances": self._instances}]}] if self._instances else [{"Reservations": []}])
        if op_name == "describe_volumes":
            return _FakePaginator([{"Volumes": self._volumes}])
        if op_name == "describe_snapshots":
            return _FakePaginator([{"Snapshots": self._snapshots}])
        raise ValueError(op_name)


class _FakeCw:
    def get_metric_statistics(self, **_kwargs):
        return {"Datapoints": [{"Timestamp": datetime.now(timezone.utc), "Average": 4.2}]}


def test_ec2_unavailable_when_no_credentials(client, auth_headers, monkeypatch):
    def _raise(*_args, **_kwargs):
        raise NoCredentialsError()

    monkeypatch.setattr("app.services.discovery_service.get_aws_client", _raise)
    resp = client.get("/api/resources/ec2?force_refresh=true", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["error_code"] == "NoCredentialsError"
    assert body["items"] == []


def test_ec2_access_denied_is_not_reported_as_empty(client, auth_headers, monkeypatch):
    def _raise(*_args, **_kwargs):
        raise ClientError(
            {"Error": {"Code": "UnauthorizedOperation", "Message": "Not authorized"}},
            "DescribeInstances",
        )

    monkeypatch.setattr("app.services.discovery_service.get_aws_client", _raise)
    resp = client.get("/api/resources/ec2?force_refresh=true", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "unavailable"
    assert body["error_code"] == "UnauthorizedOperation"


def test_ec2_true_empty_returns_empty_status(client, auth_headers, monkeypatch):
    def _fake_client(service_name, region=None):
        return _FakeEc2() if service_name == "ec2" else _FakeCw()

    monkeypatch.setattr("app.services.discovery_service.get_aws_client", _fake_client)
    resp = client.get("/api/resources/ec2?force_refresh=true", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "empty"
    assert body["count"] == 0


def test_ec2_and_ebs_discovery_success(client, auth_headers, monkeypatch):
    fake_ec2 = _FakeEc2(
        instances=[
            {
                "InstanceId": "i-0123456789abcdef0",
                "InstanceType": "t3.small",
                "State": {"Name": "running"},
                "Placement": {"AvailabilityZone": "ap-south-1a"},
                "LaunchTime": datetime.now(timezone.utc),
                "PublicIpAddress": "13.232.1.10",
                "PrivateIpAddress": "172.31.1.10",
                "Tags": [{"Key": "Name", "Value": "cloudpulse-node"}],
            }
        ],
        volumes=[
            {
                "VolumeId": "vol-0abc123",
                "VolumeType": "gp3",
                "Size": 20,
                "State": "in-use",
                "AvailabilityZone": "ap-south-1a",
                "Encrypted": True,
                "Attachments": [{"InstanceId": "i-0123456789abcdef0", "State": "attached"}],
            }
        ],
    )

    def _fake_client(service_name, region=None):
        return fake_ec2 if service_name == "ec2" else _FakeCw()

    monkeypatch.setattr("app.services.discovery_service.get_aws_client", _fake_client)
    ec2_resp = client.get("/api/resources/ec2?force_refresh=true", headers=auth_headers)
    ebs_resp = client.get("/api/resources/ebs?force_refresh=true", headers=auth_headers)

    assert ec2_resp.json()["status"] == "ok"
    assert ec2_resp.json()["items"][0]["name"] == "cloudpulse-node"
    assert ec2_resp.json()["items"][0]["cpu_utilization_avg"] == 4.2
    assert ebs_resp.json()["status"] == "ok"
    assert ebs_resp.json()["items"][0]["size_gb"] == 20
