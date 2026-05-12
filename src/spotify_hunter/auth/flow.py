"""Authorization Code with PKCE — spins up a loopback HTTP server to catch the redirect."""

from __future__ import annotations

import asyncio
import secrets
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.parse import urlencode, urlparse

import httpx

from spotify_hunter.auth.pkce import generate_code_challenge, generate_code_verifier
from spotify_hunter.auth.token_store import TokenSet
from spotify_hunter.exceptions import AuthError
from spotify_hunter.logging_setup import get_logger

_AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
_TOKEN_URL = "https://accounts.spotify.com/api/token"

_SUCCESS_HTML = b"""<!doctype html>
<html><body style="font-family:system-ui;text-align:center;padding:3rem;">
<h1>Spotify Hunter</h1>
<p>Authorisation complete. You can close this tab.</p>
</body></html>"""

_FAILURE_HTML = b"""<!doctype html>
<html><body style="font-family:system-ui;text-align:center;padding:3rem;">
<h1>Spotify Hunter</h1>
<p>Authorisation failed. Check the terminal for details.</p>
</body></html>"""

log = get_logger(__name__)


@dataclass(slots=True)
class _CallbackResult:
    code: str | None = None
    state: str | None = None
    error: str | None = None


class _CallbackHandler(BaseHTTPRequestHandler):
    result: _CallbackResult  # type: ignore[misc]  # injected by factory

    def do_GET(self) -> None:  # noqa: N802 — http.server contract
        parsed = urlparse(self.path)
        if parsed.path != urlparse(self.server.expected_path).path:  # type: ignore[attr-defined]
            self.send_response(404)
            self.end_headers()
            return
        params = dict(p.split("=", 1) for p in parsed.query.split("&") if "=" in p)
        self.result.code = params.get("code")
        self.result.state = params.get("state")
        self.result.error = params.get("error")
        body = _SUCCESS_HTML if self.result.code else _FAILURE_HTML
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:  # silence stderr noise
        return


def _make_handler(result: _CallbackResult, expected_path: str) -> type[_CallbackHandler]:
    class Handler(_CallbackHandler):
        pass

    Handler.result = result  # type: ignore[misc]
    Handler.expected_path = expected_path  # type: ignore[attr-defined]
    return Handler


class AuthorizationFlow:
    """Owns one full authorization round-trip and the token-refresh primitive."""

    def __init__(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        scopes: list[str],
        http_client: httpx.AsyncClient,
        open_browser: bool = True,
    ) -> None:
        self._client_id = client_id
        self._redirect_uri = redirect_uri
        self._scopes = scopes
        self._http = http_client
        self._open_browser = open_browser

    async def authorize(self) -> TokenSet:
        verifier = generate_code_verifier()
        challenge = generate_code_challenge(verifier)
        state = secrets.token_urlsafe(16)
        authorize_url = self._build_authorize_url(challenge, state)

        parsed = urlparse(self._redirect_uri)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"

        result = _CallbackResult()
        handler_cls = _make_handler(result, expected_path=self._redirect_uri)
        server = HTTPServer((host, port), handler_cls)
        server.expected_path = self._redirect_uri  # type: ignore[attr-defined]

        thread = Thread(target=server.handle_request, daemon=True)
        thread.start()

        log.info("auth.open_browser", url=authorize_url)
        if self._open_browser:
            webbrowser.open(authorize_url)
        else:
            log.info("auth.manual_browse_required", url=authorize_url)

        await asyncio.to_thread(thread.join, 300)  # 5 minute window
        server.server_close()

        if result.error:
            raise AuthError(f"Authorization denied: {result.error}")
        if not result.code:
            raise AuthError("Authorization timed out — no callback received within 5 minutes.")
        if result.state != state:
            raise AuthError("State mismatch — possible CSRF.")

        return await self._exchange_code(code=result.code, verifier=verifier)

    async def refresh(self, refresh_token: str) -> TokenSet:
        response = await self._http.post(
            _TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self._client_id,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code != 200:
            raise AuthError(f"Token refresh failed: {response.status_code} {response.text}")
        return TokenSet.from_response(response.json())

    async def _exchange_code(self, *, code: str, verifier: str) -> TokenSet:
        response = await self._http.post(
            _TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._redirect_uri,
                "client_id": self._client_id,
                "code_verifier": verifier,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code != 200:
            raise AuthError(f"Code exchange failed: {response.status_code} {response.text}")
        return TokenSet.from_response(response.json())

    def _build_authorize_url(self, challenge: str, state: str) -> str:
        params = {
            "client_id": self._client_id,
            "response_type": "code",
            "redirect_uri": self._redirect_uri,
            "code_challenge_method": "S256",
            "code_challenge": challenge,
            "state": state,
            "scope": " ".join(self._scopes),
        }
        return f"{_AUTHORIZE_URL}?{urlencode(params)}"
