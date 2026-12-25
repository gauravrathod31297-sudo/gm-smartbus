"""Reviewed plain-text drafts for transactional and operational email."""

from dataclasses import dataclass
from datetime import datetime
from html import escape
import re
from typing import Iterable


@dataclass(frozen=True)
class EmailDraft:
    subject: str
    body: str


def _draft(subject: str, heading: str, paragraphs: Iterable[str], closing: str) -> EmailDraft:
    body = '\n\n'.join([heading, *paragraphs, closing, 'GM SmartBus Team'])
    return EmailDraft(' '.join(subject.split())[:180], body)


def html_message(body: str) -> str:
    """Add a restrained email layout; all event data stays escaped text."""
    def safe_text(value: str) -> str:
        pieces = []
        start = 0
        for match in re.finditer(r'https?://[^\s<>]+', value):
            pieces.append(escape(value[start:match.start()]))
            url = match.group().rstrip('.,;')
            pieces.append(f'<a href="{escape(url, quote=True)}" style="color:#047857;text-decoration:underline">{escape(url)}</a>')
            pieces.append(escape(match.group()[len(url):]))
            start = match.end()
        pieces.append(escape(value[start:]))
        return ''.join(pieces).replace('\n', '<br>')

    sections = body.split('\n\n')
    title = safe_text(sections[0]) if sections else 'GM SmartBus'
    content = ''.join(f'<p style="margin:0 0 18px;line-height:1.65;color:#334155">{safe_text(section)}</p>'
                      for section in sections[1:])
    return ('<!doctype html><html><body style="margin:0;background:#f1f5f4;font-family:Arial,Helvetica,sans-serif">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f4;padding:32px 12px">'
            '<tr><td align="center"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="max-width:620px;background:#fff;border:1px solid #dbe7e1;border-radius:12px">'
            '<tr><td style="padding:26px 30px;background:#064e3b;color:#fff;font-size:20px;font-weight:bold">GM SmartBus</td></tr>'
            '<tr><td style="padding:30px"><h1 style="font-size:22px;line-height:1.3;color:#10241c;margin:0 0 22px">'
            f'{title}</h1>{content}</td></tr>'
            '</table></td></tr></table></body></html>')


def login_code(code: str) -> EmailDraft:
    return _draft('GM SmartBus | Your sign-in code', 'Sign in to GM SmartBus', [
        f'Your login code is: {code}',
        'Enter this code to complete your sign-in. It expires in 10 minutes and can be used once.',
        'If you did not try to sign in, do not share this code. Contact your company administrator if you are concerned.',
    ], 'This is an automated security email.')


def verification_code(code: str, purpose: str) -> EmailDraft:
    label = 'reset' if purpose == 'reset' else purpose
    return _draft('GM SmartBus | Password reset code' if purpose == 'reset' else 'GM SmartBus | Verification code',
                  'Reset your GM SmartBus password' if purpose == 'reset' else 'Verify your GM SmartBus account', [
        f'Your {label} code is: {code}',
        'Enter this code on the page where you requested it. It expires in 10 minutes and can be used once.',
        'If you did not request this code, you can ignore this email. Never share it with anyone.',
    ], 'This is an automated security email.')


def application_received(company: str, contact: str, email: str, phone: str, notes: str | None,
                         workspace: str, app_url: str) -> EmailDraft:
    details = [f'Company: {company}', f'Contact person: {contact}', f'Email: {email}',
               f'Phone: {phone or "Not provided"}', f'Proposed workspace: {workspace}',
               f'Interest / notes: {notes or "Not provided"}']
    return _draft(f'GM SmartBus | New client application: {company}', 'New client application', [
        'A company has requested access to GM SmartBus. Please review the details before approving the application.',
        '\n'.join(details),
        f'Review: {app_url.rstrip("/")}/ (Platform dashboard → Applications). The client database is created only after approval.',
    ], 'This notice was sent to platform administrators.')


def application_pending(company: str) -> EmailDraft:
    return _draft(f'GM SmartBus | Application received for {company}', 'Thank you for your interest', [
        f'We have received the GM SmartBus application for {company}. Our platform team will review the details.',
        'Your workspace and client database will be created only after approval. We will email you when the workspace is ready; no action is needed right now.',
        'If you did not submit this application, contact the GM SmartBus platform administrator.',
    ], 'Thank you for considering GM SmartBus.')


def application_declined(company: str) -> EmailDraft:
    return _draft(f'GM SmartBus | Update on {company} application', 'Application update', [
        f'Thank you for your interest in GM SmartBus. We are unable to approve the application for {company} at this time.',
        'No company workspace or client database was created. If you believe this decision was made in error, please contact the GM SmartBus platform administrator.',
    ], 'Thank you for considering GM SmartBus.')


def workspace_ready(company: str, workspace: str, app_url: str) -> EmailDraft:
    return _draft(f'GM SmartBus | {company} workspace is ready', f'Welcome, {company}', [
        'Your GM SmartBus application has been approved, and your company workspace is ready.',
        f'Workspace: {workspace}',
        f'Get started: open {app_url.rstrip("/")}/, choose Forgot password, and use this email address to set your password. Then sign in and complete the email verification step.',
        'After signing in, review your company settings, users, routes and device setup. Your company administrator can configure SMTP for company email delivery.',
    ], 'If you did not request this account, contact the GM SmartBus platform administrator.')


def invitation(name: str, workspace: str, app_url: str) -> EmailDraft:
    return _draft('GM SmartBus | You have been invited', f'Hello {name},', [
        f'You have been invited to the {workspace} company workspace in GM SmartBus.',
        f'To activate access, open {app_url.rstrip("/")}/, choose Forgot password and enter this email address. Set your password using the one-time code you receive.',
        'Your role and access are managed by your company administrator. No password is included in this invitation.',
    ], 'If you were not expecting this invitation, you can ignore this email.')


def administrator_reset(code: str, link: str) -> EmailDraft:
    return _draft('GM SmartBus | Password reset requested by your administrator', 'Reset your password', [
        'Your administrator requested a password reset for your account.',
        f'Your reset code is: {code}',
        f'Open {link} and enter the code with a new password. The code expires in 10 minutes.',
        'You can also open the login page and choose Forgot password to request a fresh code. If this was unexpected, contact your administrator.',
    ], 'This is an automated security email.')


def smtp_test() -> EmailDraft:
    return _draft('GM SmartBus | Email delivery test', 'Email delivery test', [
        'Your GM SmartBus workspace requested a test message. Receiving this email confirms that the configured SMTP service delivered it to this inbox.',
        'If you did not request this test, ask your company administrator to review the email settings.',
    ], 'This is an automated test email.')


def deployment_links(artifacts: Iterable[tuple[str, str, str, str]]) -> EmailDraft:
    details = '\n\n'.join(f'{name} (version {version})\nDownload: {url}\nSHA-256: {sha}'
                           for name, version, url, sha in artifacts)
    return _draft('GM SmartBus | Device installation files', 'Device installation files', [
        'Your administrator has shared the approved GM SmartBus device installation files:',
        details,
        'Download only from these links and verify each SHA-256 checksum before installation. Ask your administrator for the separate one-time device activation code. Installation files do not contain credentials.',
    ], 'Contact your company administrator if you need installation assistance.')


def device_status(device: str, bus: str, status: str) -> EmailDraft:
    offline = status == 'offline'
    return _draft('GM SmartBus | Device offline' if offline else 'GM SmartBus | Device connection restored',
                  'Device connection alert', [
        f'Device: {device}\nBus: {bus}\nStatus: {"Offline during an active trip" if offline else "Connection restored"}',
        'Open your company dashboard → Notifications to check the latest device status and trip details.',
        'If the device is offline, check its power, GPS and network connection when it is safe to do so.' if offline
        else 'The device has reconnected. Please confirm that live GPS updates have resumed.',
    ], 'You are receiving this because you enabled device connection alerts.')


def trip_status(registration: str, route: str, direction: str, action: str, occurred_at: datetime) -> EmailDraft:
    return _draft(f'GM SmartBus | Trip {action}: {registration}', 'Trip update', [
        f'Bus: {registration}\nRoute: {route}\nDirection: {direction.upper()}\nStatus: {action.capitalize()}\nTime: {occurred_at.isoformat()}',
        'Open your company dashboard → Reports → Trips for the trip history.',
    ], 'You are receiving this because you enabled trip alerts.')
