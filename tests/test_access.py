"""View Mode and Edit Mode: nobody changes anything without the edit password."""

import logging
import re

import pytest

from app import access, create_app
from app.db import db
from app.demo import PROJECT_NAME, seed_demo
from app.models import Project

from .conftest import TEST_PASSWORD, edit_client

CHANGES = ("POST", "PUT", "PATCH", "DELETE")


def make_app(**config):
    return create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
            "SESSION_COOKIE_SECURE": False,
            "EDIT_PASSWORD": TEST_PASSWORD,
            **config,
        }
    )


@pytest.fixture
def site():
    """The app as it runs on the server: CSRF checks on, the DentEase data in the database."""
    app = make_app()
    with app.app_context():
        db.create_all()
        seed_demo()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def visitor(site):
    return site.test_client()


def snapshot():
    """Every row of every table."""
    db.session.rollback()
    return {
        table.name: sorted(map(repr, db.session.execute(table.select()).all()))
        for table in db.metadata.sorted_tables
    }


def token(client):
    page = client.get("/unlock").get_data(as_text=True)
    found = re.search(r'name="csrf_token" value="([^"]+)"', page)
    if found:
        return found.group(1)
    with client.session_transaction() as session:
        return session.setdefault("csrf_token", "t" * 43)


def unlock(client, password=TEST_PASSWORD, address="203.0.113.7", **data):
    return client.post(
        "/unlock",
        data={"csrf_token": token(client), "password": password, **data},
        headers={"X-Forwarded-For": address},
    )


def routes(app, method):
    """(rule, a real URL) for every route of the app that takes this method."""
    for rule in app.url_map.iter_rules():
        if method in rule.methods and rule.endpoint != "static":
            if not rule.endpoint.startswith("access."):
                yield rule.rule, re.sub(r"<int:\w+>", "1", rule.rule)


# --- every route, without the password -----------------------------------------------


def test_every_change_is_refused_and_nothing_is_written(site, visitor):
    before = snapshot()
    csrf = token(visitor)  # a valid token: only the missing Edit Mode can stop these
    fields = {
        "csrf_token": csrf, "name": "Hacked", "title": "Hacked", "code": "X-1",
        "acceptance_criteria": "x", "epic_id": "1", "requirement_id": "1", "priority": "High",
        "requirement_ids": "1", "action": "x", "expected": "x", "direction": "up", "to": "Closed",
    }  # fmt: skip
    urls = list(routes(site, "POST"))
    assert len(urls) == 21  # every change the app can make
    for rule, url in urls:
        for method in CHANGES:
            response = visitor.open(url, method=method, data=fields)
            assert response.status_code == 403, (method, rule)
    assert snapshot() == before


def test_changes_without_a_csrf_token_are_still_refused_in_both_modes(site, visitor):
    before = snapshot()
    for client in (visitor, edit_client(site)):
        for rule, url in routes(site, "POST"):
            assert client.post(url, data={"name": "Hacked"}).status_code == 400, rule
    assert snapshot() == before


def test_unknown_paths_do_not_accept_changes(visitor):
    assert visitor.post("/nope", data={"csrf_token": token(visitor)}).status_code == 403


def test_a_new_route_is_protected_without_extra_work(site, visitor):
    """The guard looks at the method, so a forgotten check on a new route does no harm."""
    site._got_first_request = False  # allow one more route for this test
    site.add_url_rule("/new", "new", lambda: "changed", methods=["POST"])
    assert visitor.post("/new", data={"csrf_token": token(visitor)}).status_code == 403


def test_every_page_can_be_read_and_reading_writes_nothing(site, visitor):
    before = snapshot()
    forms = {rule for rule, _ in routes(site, "POST")}
    pages = 0
    for rule, url in routes(site, "GET"):
        response = visitor.get(url)
        if rule in forms:
            assert response.status_code == 302, rule
            assert response.location.startswith("/unlock?next="), rule
        else:
            assert response.status_code in (200, 302), rule
            assert "/unlock?next" not in (response.location or ""), rule
            pages += 1
    assert pages == 13  # 11 pages and the two health checks
    for _, url in routes(site, "GET"):
        edit_client(site).get(url)
    assert snapshot() == before


def test_health_checks_need_no_password(visitor):
    assert visitor.get("/healthz").status_code == 200
    assert visitor.get("/readyz").status_code == 200


# --- what the pages show -------------------------------------------------------------


def project_pages(site):
    return [url for rule, url in routes(site, "GET") if rule not in
            {post for post, _ in routes(site, "POST")} and not url.endswith("z")]  # fmt: skip


def test_view_mode_shows_no_edit_controls(site, visitor):
    forms = {url for _, url in routes(site, "POST")}
    for url in project_pages(site):
        html = visitor.get(url, follow_redirects=True).get_data(as_text=True)
        assert "View Mode" in html and "Edit Mode" not in html, url
        assert 'method="post"' not in html, url
        for link in re.findall(r'href="([^"?#]+)', html):
            assert re.sub(r"\d+", "1", link) not in forms, (url, link)


def test_edit_mode_shows_its_badge_and_the_controls(site):
    html = edit_client(site).get("/projects/1").get_data(as_text=True)
    assert "Edit Mode" in html and "View Mode" not in html and "Log out" in html
    assert "Edit project" in html and "Add epic" in html


# --- the password --------------------------------------------------------------------


def test_the_right_password_allows_changes_and_log_out_ends_it(visitor):
    response = unlock(visitor, next="/projects/new")
    assert response.status_code == 302 and response.location == "/projects/new"
    page = visitor.get("/projects/new").get_data(as_text=True)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    made = visitor.post("/projects/new", data={"csrf_token": csrf, "name": "Mine"})
    assert made.status_code == 302
    assert db.session.query(Project).filter_by(name="Mine").count() == 1
    assert visitor.post("/lock", data={"csrf_token": csrf}).status_code == 302
    late = visitor.post("/projects/new", data={"csrf_token": token(visitor), "name": "Late"})
    assert late.status_code == 403
    assert db.session.query(Project).filter_by(name="Late").count() == 0


@pytest.mark.parametrize("password", ["", "wrong", TEST_PASSWORD + " ", TEST_PASSWORD[:-1], "ş"])
def test_a_wrong_password_keeps_view_mode(visitor, password):
    response = unlock(visitor, password)
    assert response.status_code == 403 and b"Wrong password" in response.data
    assert b"View Mode" in visitor.get("/").data


def test_the_unlock_form_needs_a_csrf_token(visitor):
    assert visitor.post("/unlock", data={"password": TEST_PASSWORD}).status_code == 400
    assert b"View Mode" in visitor.get("/").data


@pytest.mark.parametrize("configured", ["", "short", "elevenchars"])
def test_a_missing_or_short_password_means_nobody_can_edit(configured):
    app = make_app(EDIT_PASSWORD=configured)
    client = app.test_client()
    assert b"Edit Mode is turned off" in client.get("/unlock").data
    with client.session_transaction() as session:
        session["csrf_token"] = "t"
    tried = client.post("/unlock", data={"csrf_token": "t", "password": configured})
    assert b"Edit Mode is turned off" in tried.data
    assert client.post("/projects/new", data={"csrf_token": "t", "name": "x"}).status_code == 403
    # Even a session with a correct signature is refused.
    assert edit_client(app).get("/projects/new").status_code == 302


def test_the_password_comes_from_the_environment_only(monkeypatch):
    settings = {"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"}
    monkeypatch.delenv("EDIT_PASSWORD", raising=False)
    assert create_app(settings).config["EDIT_PASSWORD"] == ""
    monkeypatch.setenv("EDIT_PASSWORD", TEST_PASSWORD + "\n")
    assert create_app(settings).config["EDIT_PASSWORD"] == TEST_PASSWORD


def test_the_password_is_never_shown_logged_or_stored_in_the_cookie(site, caplog):
    with caplog.at_level(logging.DEBUG):
        app = make_app()
        with app.app_context():
            db.create_all()
        client = app.test_client()
        pages = [unlock(client, "wrong-guess-99"), unlock(client), client.get("/")]
        with client.session_transaction() as session:
            assert TEST_PASSWORD not in str(dict(session))
    for page in pages:
        text = page.get_data(as_text=True) + str(page.headers)
        assert TEST_PASSWORD not in text and "wrong-guess-99" not in text
    assert TEST_PASSWORD not in caplog.text and "wrong-guess-99" not in caplog.text


# --- sessions ------------------------------------------------------------------------


def test_edit_mode_ends_after_some_hours(visitor, monkeypatch):
    unlock(visitor)
    assert b"Edit Mode" in visitor.get("/").data
    later = access.time.time() + access.SESSION_HOURS * 3600 + 1
    monkeypatch.setattr(access.time, "time", lambda: later)
    assert b"View Mode" in visitor.get("/").data


def test_a_new_password_ends_open_sessions(site, visitor):
    unlock(visitor)
    site.config["EDIT_PASSWORD"] = "another-password-456"  # pragma: allowlist secret
    assert b"View Mode" in visitor.get("/").data


def test_a_forged_session_is_refused(site, visitor):
    with visitor.session_transaction() as session:
        session[access.EDIT_UNTIL] = 9999999999
        session[access.EDIT_PROOF] = "0" * 64
    assert b"View Mode" in visitor.get("/").data
    visitor.set_cookie("session", "eyJlZGl0X3VudGlsIjo5OTk5OTk5OTk5fQ.forged.signature")
    assert b"View Mode" in visitor.get("/").data


def test_unlocking_starts_a_fresh_session_with_a_safe_cookie():
    app = make_app(SESSION_COOKIE_SECURE=True)
    client = app.test_client()
    page = client.get("/unlock", base_url="https://localhost").get_data(as_text=True)
    old = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    response = client.post(
        "/unlock",
        data={"csrf_token": old, "password": TEST_PASSWORD},
        base_url="https://localhost",
        headers={"Referer": "https://localhost/unlock"},
    )
    cookie = response.headers["Set-Cookie"]
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie
    reused = client.post("/lock", data={"csrf_token": old}, base_url="https://localhost")
    assert reused.status_code == 400


# --- HTTPS ---------------------------------------------------------------------------


def test_plain_http_visitors_are_sent_to_https():
    client = make_app(SESSION_COOKIE_SECURE=True).test_client()
    plain = {"CF-Visitor": '{"scheme":"http"}', "Host": "qt.test"}
    for path in ("/unlock?next=/projects/1", "/healthz"):
        response = client.get(path, headers=plain)
        assert response.status_code == 301 and response.location == f"https://qt.test{path}"
    sent = client.post("/unlock", data={"password": TEST_PASSWORD}, headers=plain)
    assert sent.status_code == 301 and "Set-Cookie" not in sent.headers


@pytest.mark.parametrize("visitor", [None, '{"scheme":"https"}', "nonsense"])
def test_https_visitors_and_health_checks_are_not_redirected(visitor):
    client = make_app(SESSION_COOKIE_SECURE=True).test_client()
    # The hops behind Cloudflare may say http: that must never cause a redirect loop.
    headers = {"X-Forwarded-Proto": "http"} | ({"CF-Visitor": visitor} if visitor else {})
    response = client.get("/healthz", headers=headers)
    assert response.status_code == 200
    assert response.headers["Strict-Transport-Security"] == "max-age=31536000"


def test_local_runs_over_plain_http_still_work():
    response = make_app().test_client().get("/healthz", headers={"CF-Visitor": '{"scheme":"http"}'})
    assert response.status_code == 200
    assert "Strict-Transport-Security" not in response.headers


# --- rate limit ----------------------------------------------------------------------


def test_five_wrong_passwords_block_one_client_for_a_while(site, visitor, monkeypatch):
    for _ in range(access.MAX_PER_CLIENT):
        assert unlock(visitor, "wrong").status_code == 403
    blocked = unlock(visitor)  # the right password does not help now
    assert blocked.status_code == 429 and b"Too many wrong passwords" in blocked.data
    assert unlock(site.test_client()).status_code == 429  # a new session does not help
    forged = unlock(visitor, address="198.51.100.1, 203.0.113.7")  # nor an invented address
    assert forged.status_code == 429
    assert unlock(site.test_client(), address="203.0.113.8").status_code == 302
    later = access.time.time() + access.WINDOW + 1
    monkeypatch.setattr(access.time, "time", lambda: later)
    assert unlock(visitor).status_code == 302


def test_many_addresses_together_are_limited_too(site, visitor):
    for number in range(access.MAX_ALL):
        assert unlock(visitor, "wrong", address=f"198.51.100.{number}").status_code == 403
    assert unlock(visitor, address="203.0.113.99").status_code == 429
    assert len(site.extensions["unlock_limit"].failures) == access.MAX_ALL


def test_the_limit_does_not_touch_an_open_edit_session(site, visitor):
    editor = edit_client(site)
    for _ in range(access.MAX_PER_CLIENT):
        unlock(visitor, "wrong")
    assert editor.get("/projects/new").status_code == 200


def test_a_right_password_resets_the_count(site):
    for _ in range(3):
        client = site.test_client()
        for _ in range(access.MAX_PER_CLIENT - 1):
            unlock(client, "wrong")
        assert unlock(client).status_code == 302


# --- redirects and data --------------------------------------------------------------


@pytest.mark.parametrize(
    "target", ["//evil.test", "https://evil.test", "/\\evil.test", "/\t/evil.test", "evil", ""]
)
def test_unlock_never_redirects_to_another_site(visitor, target):
    assert unlock(visitor, next=target).location == "/"


def test_view_mode_adds_no_table_and_keeps_the_demo_data(site, visitor):
    assert len(db.metadata.sorted_tables) == 9
    html = visitor.get("/").get_data(as_text=True)
    assert PROJECT_NAME.split(" ")[0] in html
