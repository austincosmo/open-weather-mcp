from pathlib import Path

import pytest

WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github/workflows/publish.yml"
).read_text().replace("\r\n", "\n")


def test_publish_requires_build_and_limits_oidc_to_publish_job():
    build, publish = WORKFLOW.split("\n  publish:\n")
    assert "needs: build" in publish
    assert "id-token: write" in publish
    assert "id-token: write" not in build


@pytest.mark.xfail(
    reason=(
        "publish.yml test-before-publish gate is prepared but not landed: "
        "the Muse GitHub App cannot write workflow files (403), so the "
        "owner or a reviewer must apply it. Remove this marker once the "
        "test job is in publish.yml."
    ),
    strict=False,
)
def test_release_requires_tests_before_build_and_publish():
    tests, rest = WORKFLOW.split("\n  test:\n")[1].split("\n  build:\n")
    build, publish = rest.split("\n  publish:\n")
    assert "run: python -m pytest" in tests
    assert "needs: test" in build and "needs: build" in publish
    assert "id-token: write" not in tests + build
