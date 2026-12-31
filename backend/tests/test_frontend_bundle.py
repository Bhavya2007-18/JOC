import main
from tests.helpers import make_client
from utils.frontend import find_ui, is_ui_built

INDEX = '<script type="module" src="/assets/app.js"></script><link rel="stylesheet" href="/assets/app.css">'


def build(folder, *assets):
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text(INDEX, encoding="utf-8")
    for name in assets:
        (folder / "assets" / name).write_text("", encoding="utf-8")
    return folder


def test_index_without_its_assets_is_not_a_built_ui(tmp_path):
    stale = build(tmp_path / "stale", "app.css")
    complete = build(tmp_path / "complete", "app.js", "app.css")
    assert not is_ui_built(tmp_path / "missing")
    assert not is_ui_built(stale)
    assert find_ui([stale, complete]) == complete
    assert find_ui([stale]) is None


def test_missing_ui_explains_how_to_build_it(monkeypatch):
    monkeypatch.setattr(main, "frontend_dist", None)
    client = make_client()
    for path in ("/", "/storage"):
        response = client.get(path)
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("text/html")
        assert "npm run build" in response.text
    assert client.get("/api/nope").status_code == 404
    assert client.get("/docs").status_code == 200


def test_built_ui_is_served_but_nothing_outside_it(monkeypatch, tmp_path):
    ui = build(tmp_path / "ui", "app.js", "app.css")
    build(tmp_path / "ui_private", "app.js", "app.css")
    (tmp_path / "ui_private" / "secret.txt").write_text("secret", encoding="utf-8")
    monkeypatch.setattr(main, "frontend_dist", ui)
    client = make_client()
    assert client.get("/storage").text == INDEX
    assert "secret" not in client.get("/..%2fui_private%2fsecret.txt").text
