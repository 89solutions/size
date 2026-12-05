from sizefinder.fetch import Page, looks_blocked


def test_blocked_statuses():
    assert looks_blocked(Page("u", 403, "Forbidden"))
    assert looks_blocked(Page("u", 429, ""))
    assert not looks_blocked(Page("u", 404, "Not found"))


def test_challenge_page():
    assert looks_blocked(Page("u", 200, "<title>Just a moment...</title><div id=cf-chl-widget>"))


def test_normal_page_with_recaptcha_is_not_blocked():
    html = '<script src="https://www.google.com/recaptcha/api.js"></script>' + "<p>boots</p>" * 10_000
    assert not looks_blocked(Page("u", 200, html))
    assert not looks_blocked(Page("u", 200, '<html><script src="/recaptcha.js"></script>Small page</html>'))
