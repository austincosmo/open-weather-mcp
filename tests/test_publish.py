from pathlib import Path


def test_release_requires_tests_before_build_and_publish():
    workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/publish.yml").read_text()
    tests, rest = workflow.split("\n  test:\n")[1].split("\n  build:\n")
    build, publish = rest.split("\n  publish:\n")
    assert "run: python -m pytest" in tests
    assert "needs: test" in build and "needs: build" in publish
    assert "id-token: write" not in tests + build
