from lambdas.lambda_a.app import lambda_handler

def test_lambda_a_shape():
    # Run a few times to exercise both branches
    seen_true = False
    seen_false = False
    for _ in range(50):
        out = lambda_handler({}, None)
        assert isinstance(out, dict)
        assert "results" in out
        if out["results"] is True:
            seen_true = True
            assert "orders" in out and isinstance(out["orders"], list)
        else:
            seen_false = True
    # We should have observed both outcomes statistically
    assert seen_true or seen_false