import os
import types
import pytest
import lambdas.lambda_b.app as mod

class StubS3:
    def __init__(self): self.saved = []
    def put_object(self, Bucket, Key, Body): self.saved.append((Bucket, Key, Body)); return {}

def test_lambda_b_accepts_and_writes(monkeypatch, tmp_path):
    monkeypatch.setenv("LOG_BUCKET", "dummy-bucket")
    stub = StubS3()
    monkeypatch.setattr(mod, "s3", stub)
    out = mod.lambda_handler({"status": "accepted", "power": 1}, None)
    assert out["ok"] is True
    assert len(stub.saved) == 1
    b, key, body = stub.saved[0]
    assert b == "dummy-bucket"
    assert key.startswith("orders/order_")

def test_lambda_b_rejects(monkeypatch):
    monkeypatch.setenv("LOG_BUCKET", "dummy-bucket")
    stub = StubS3()
    monkeypatch.setattr(mod, "s3", stub)
    with pytest.raises(ValueError):
        mod.lambda_handler({"status": "rejected", "power": 2}, None)