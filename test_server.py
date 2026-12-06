from contextlib import contextmanager
from types import SimpleNamespace
from time import time
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import MagicMock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from server import Settings, OwnerTokenVerifier, build_server
from yahoo_read import Message, app_password_inbox

CONFIG = Settings("https://mcp.example.com/mcp", "https://auth.example.com/",
                  "https://auth.example.com/.well-known/jwks.json",
                  "owner", "chatgpt-client", "owner@yahoo.com", "fixture-pass")


class TestAuth(IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    async def check(self, **overrides):
        claims = {"iss": CONFIG.issuer, "aud": CONFIG.resource, "sub": "owner",
                  "client_id": "chatgpt-client", "scope": "mail.read", "exp": int(time()) + 30}
        claims.update(overrides)
        token = jwt.encode(claims, self.key, algorithm="RS256", headers={"kid": "test"})
        verifier = OwnerTokenVerifier(CONFIG)
        with patch.object(verifier.keys, "get_signing_key_from_jwt",
                          return_value=SimpleNamespace(key=self.key.public_key())):
            return await verifier.verify_token(token)

    async def test_only_accepts_owner_with_correct_audience_and_permission(self):
        self.assertIsNotNone(await self.check())
        for claim, value in {"sub": "another-user", "aud": "other-app", "client_id": "other-client",
                             "scope": "profile", "iss": "https://other.test", "exp": 1}.items():
            with self.subTest(claim=claim):
                self.assertIsNone(await self.check(**{claim: value}))


class TestMailAndMCP(TestCase):
    def test_locks_mcp_behind_oauth_and_publishes_resource_metadata(self):
        app = build_server(CONFIG).streamable_http_app()
        with TestClient(app, base_url="https://mcp.example.com") as client:
            response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            self.assertEqual(response.status_code, 401)
            metadata = client.get("/.well-known/oauth-protected-resource/mcp")
            self.assertEqual(metadata.status_code, 200)
            self.assertEqual(metadata.json()["resource"], CONFIG.resource)

    def test_app_password_opens_read_only(self):
        with patch("yahoo_read.IMAP4_SSL") as connect:
            client = connect.return_value.__enter__.return_value
            client.select.return_value = ("OK", [b"1"])
            with app_password_inbox(CONFIG.yahoo_address, CONFIG.yahoo_app_password):
                pass
            self.assertEqual(connect.call_args.args[:2], ("imap.mail.yahoo.com", 993))
            client.login.assert_called_once_with(CONFIG.yahoo_address, CONFIG.yahoo_app_password)
            client.select.assert_called_once_with("INBOX", readonly=True)

    def test_authorized_mcp_search_and_read_expose_no_credentials(self):
        @contextmanager
        def fake_inbox(address, password):
            self.assertEqual(address, CONFIG.yahoo_address)
            self.assertEqual(password, CONFIG.yahoo_app_password)
            yield MagicMock()

        from mcp.server.auth.provider import AccessToken
        from unittest.mock import AsyncMock
        accepted = AccessToken(token="fixture", client_id=CONFIG.client_id, scopes=["mail.read"])
        msg = Message(4, "Recibo", "contato@example.com", "", "Texto de teste")
        with patch("server.OwnerTokenVerifier.verify_token", new=AsyncMock(return_value=accepted)), \
             patch("server.app_password_inbox", new=fake_inbox), patch("server.search", return_value=[msg]), \
             patch("server.read", return_value=msg):
            app = build_server(CONFIG).streamable_http_app()
            with TestClient(app, base_url="https://mcp.example.com") as client:
                headers = {"Authorization": "Bearer fixture", "Accept": "application/json, text/event-stream"}
                for name, args in [("pesquisar_yahoo", {"assunto": "Recibo"}), ("ler_yahoo", {"uid": 4})]:
                    response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1,
                        "method": "tools/call", "params": {"name": name, "arguments": args}})
                    self.assertEqual(response.status_code, 200)
                    self.assertFalse(response.json()["result"].get("isError"), response.text)
                    self.assertIn("Recibo", response.text)
                    self.assertNotIn(CONFIG.yahoo_app_password, response.text)
                    self.assertEqual("Texto de teste" in response.text, name == "ler_yahoo")

    def test_panel_is_authenticated_and_cannot_accept_credentials(self):
        from dataclasses import replace
        from mcp.server.auth.provider import AccessToken
        from unittest.mock import AsyncMock
        from server import SETUP_URI

        config = replace(CONFIG, yahoo_address="disabled@example.invalid", yahoo_app_password="not-a-real-password")
        accepted = AccessToken(token="fixture", client_id=config.client_id, scopes=["mail.read"])
        with patch("server.OwnerTokenVerifier.verify_token", new=AsyncMock(return_value=accepted)), \
             patch("server.app_password_inbox") as inbox:
            app = build_server(config).streamable_http_app()
            with TestClient(app, base_url="https://mcp.example.com") as client:
                headers = {"Authorization": "Bearer fixture", "Accept": "application/json, text/event-stream"}

                def call(method, **params):
                    response = client.post("/mcp", headers=headers, json={
                        "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
                    })
                    self.assertEqual(response.status_code, 200)
                    return response.json()["result"]

                tools = {tool["name"]: tool for tool in call("tools/list")["tools"]}
                setup = tools["configurar_yahoo"]
                self.assertEqual(setup["_meta"]["ui"]["resourceUri"], SETUP_URI)
                self.assertFalse(setup["inputSchema"].get("properties"))
                ui = call("resources/read", uri=SETUP_URI)["contents"][0]
                self.assertEqual(ui["mimeType"], "text/html;profile=mcp-app")
                self.assertIn("Testar conexão", ui["text"])
                self.assertIn("https://dashboard.render.com", ui["_meta"]["openai/widgetCSP"]["redirect_domains"])
                self.assertNotIn("<input", ui["text"])
                self.assertNotIn(config.yahoo_app_password, ui["text"])
                for name in ("configurar_yahoo", "testar_conexao_yahoo"):
                    self.assertEqual(call("tools/call", name=name, arguments={})["structuredContent"],
                                     {"status": "pending"})
                inbox.assert_not_called()

    def test_connection_test_never_fetches_a_message(self):
        from mcp.server.auth.provider import AccessToken
        from unittest.mock import AsyncMock
        accepted = AccessToken(token="fixture", client_id=CONFIG.client_id, scopes=["mail.read"])
        with patch("server.OwnerTokenVerifier.verify_token", new=AsyncMock(return_value=accepted)), \
             patch("server.app_password_inbox") as inbox:
            mailbox = inbox.return_value.__enter__.return_value
            with TestClient(build_server(CONFIG).streamable_http_app(),
                            base_url="https://mcp.example.com") as client:
                response = client.post("/mcp", headers={
                    "Authorization": "Bearer fixture", "Accept": "application/json, text/event-stream",
                }, json={"jsonrpc":"2.0", "id":1, "method":"tools/call",
                         "params":{"name":"testar_conexao_yahoo","arguments":{}}})
                self.assertEqual(response.json()["result"]["structuredContent"], {"status":"connected"})
                mailbox.uid.assert_not_called()

    def test_sites_bridge_rejects_anonymous_and_does_not_leak_secret(self):
        key = "A" * 44
        with patch.dict("os.environ", {"SITES_BRIDGE_KEY": key}):
            mcp = build_server(CONFIG)
        with TestClient(mcp.streamable_http_app(), base_url="https://mcp.example.com") as client:
            endpoint = "/private-mail-bridge"
            self.assertEqual(client.post(endpoint, json={"action":"setup"}).status_code, 401)
            self.assertEqual(client.post(endpoint, headers={"X-Mail-Bridge-Key":"wrong"},
                                         json={"action":"setup"}).status_code, 401)
            auth = {"X-Mail-Bridge-Key": key}
            result = client.post(endpoint, headers=auth, json={"action":"setup"})
            self.assertEqual(result.json(), {"result":{"status":"ready"}})
            self.assertIn("no-store", result.headers["Cache-Control"])
            self.assertNotIn(key, result.text)
            self.assertEqual(client.post(endpoint, headers=auth,
                                         json={"action":"send"}).status_code, 400)
