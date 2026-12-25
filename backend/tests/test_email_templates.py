from app import email_templates as templates


def test_email_html_escapes_applicant_content_and_preserves_safe_link():
    draft = templates.application_received('Test <script>alert(1)</script>\nCompany', 'Applicant',
        'applicant@example.com', '+919876543210', '<img src=x onerror=alert(1)>',
        'example-company', 'https://smartbus.example.com')
    html = templates.html_message(draft.body)
    assert '<script>' not in html and '<img src=x' not in html
    assert '&lt;script&gt;' in html and '&lt;img' in html
    assert 'href="https://smartbus.example.com/"' in html
    assert '\n' not in draft.subject


def test_login_and_reset_drafts_keep_one_time_code_in_plain_text():
    for draft in (templates.login_code('123456'), templates.verification_code('sample-token', 'reset')):
        assert 'code is: ' in draft.body
        assert '10 minutes' in draft.body
        assert 'share' in draft.body.lower()
