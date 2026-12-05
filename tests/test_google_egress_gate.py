"""Google REST taşıması tek egress kapısına bağlıdır."""
import unittest
from unittest import mock

from modules import egress_gate, google_api, publish_services


class _FakeClient:
    def __init__(self):
        self.calls = []

    def request(self, uri, method="GET", *args, **kwargs):
        self.calls.append((uri, method, args, kwargs))
        return {"ok": True}


class GoogleEgressGateTests(unittest.TestCase):
    def test_get_maps_to_http_request_and_forwards(self):
        client = _FakeClient()
        wrapped = google_api._gate_authorized_client(client, service="gmail")
        uri = "https://gmail.googleapis.com/gmail/v1/users/me/profile"
        with mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            self.assertEqual(wrapped.request(uri), {"ok": True})
        require.assert_called_once_with(
            destination=uri, purpose="Google gmail",
            operation=egress_gate.HTTP_REQUEST,
            data_class=egress_gate.PRIVATE, body=None, permission=True,
        )
        self.assertEqual(client.calls[0][0], uri)
        self.assertEqual(client.calls[0][1], "GET")

    def test_write_methods_map_to_api_write_and_pass_body(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                client = _FakeClient()
                wrapped = google_api._gate_authorized_client(client, service="gmail")
                uri = "https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send"
                with mock.patch.object(google_api.egress_gate, "require",
                                       return_value={"ok": True}) as require:
                    wrapped.request(uri, method, b"govde")
                self.assertEqual(require.call_args.kwargs["operation"], egress_gate.API_WRITE)
                self.assertEqual(require.call_args.kwargs["body"], b"govde")
                self.assertEqual(client.calls[0][1], method)

    def test_gate_denial_prevents_the_network_call(self):
        client = _FakeClient()
        wrapped = google_api._gate_authorized_client(client, service="gmail")
        denied = egress_gate.EgressDenied("EGRESS_PRIVACY_MODE_WEB",
                                          "Gizli modda web işlemleri kapalı.",
                                          egress_gate.PRIVATE)
        with mock.patch.object(google_api.egress_gate, "require", side_effect=denied):
            with self.assertRaises(egress_gate.EgressDenied):
                wrapped.request("https://gmail.googleapis.com/gmail/v1/users/me/profile",
                                "POST", b"govde")
        self.assertEqual(client.calls, [])

    def test_hidden_mode_denies_google_before_network(self):
        client = _FakeClient()
        wrapped = google_api._gate_authorized_client(client, service="gmail")
        with mock.patch.object(egress_gate.privacy, "mode", return_value="gizli"):
            with self.assertRaises(egress_gate.EgressDenied):
                wrapped.request("https://gmail.googleapis.com/gmail/v1/users/me/profile")
        self.assertEqual(client.calls, [])

    def test_service_uses_the_gated_transport(self):
        client = _FakeClient()
        with mock.patch.object(google_api, "_creds") as creds, \
             mock.patch("httplib2.Http") as http, \
             mock.patch("google_auth_httplib2.AuthorizedHttp", return_value=client) as auth, \
             mock.patch("googleapiclient.discovery.build") as build, \
             mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            service = google_api._service("gmail", "v1")
            self.assertIs(service, build.return_value)
            client.request("https://gmail.googleapis.com/gmail/v1/users/me/profile")
        auth.assert_called_once_with(creds.return_value, http=http.return_value)
        self.assertIs(build.call_args.kwargs["http"], client)
        self.assertEqual(require.call_args.kwargs["purpose"], "Google gmail")

    def test_tasks_uses_the_gated_transport(self):
        client = _FakeClient()
        with mock.patch.object(google_api, "_creds") as creds, \
             mock.patch("httplib2.Http"), \
             mock.patch("google_auth_httplib2.AuthorizedHttp", return_value=client), \
             mock.patch("googleapiclient.discovery.build"), \
             mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            google_api.tasks_service()
            client.request("https://tasks.googleapis.com/tasks/v1/users/@me/lists")
        creds.assert_called_once_with(google_api.TASKS_TOKEN, google_api.TASKS_SCOPES, False)
        self.assertEqual(require.call_args.kwargs["purpose"], "Google Tasks")

    def test_publish_google_write_uses_the_gated_transport(self):
        client = _FakeClient()
        with mock.patch.object(google_api, "_creds", return_value=mock.Mock()), \
             mock.patch("httplib2.Http"), \
             mock.patch("google_auth_httplib2.AuthorizedHttp", return_value=client), \
             mock.patch("googleapiclient.discovery.build"), \
             mock.patch.object(publish_services, "_APPROVED_CONNECTION") as approved, \
             mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            approved.get.return_value = None
            publish_services.google_service("gmail")
            client.request("https://gmail.googleapis.com/upload/gmail/v1/users/me/messages/send",
                           "POST", b"raw")
        self.assertEqual(require.call_args.kwargs["operation"], egress_gate.API_WRITE)
        self.assertEqual(require.call_args.kwargs["purpose"], "Google gmail")

    def test_oauth_refresh_is_gated_before_inner_request(self):
        inner = mock.Mock(return_value={"ok": True})
        request = google_api._OAuthEgressRequest(inner, service="gmail")
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        with mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            self.assertEqual(request("https://oauth2.googleapis.com/token", "POST",
                                     b"refresh_token=secret", headers), {"ok": True})
        require.assert_called_once_with(
            destination="https://oauth2.googleapis.com/token",
            purpose="Google gmail token yenileme",
            operation=egress_gate.API_WRITE,
            data_class=egress_gate.PRIVATE,
            permission=True,
            destination_allowlist=google_api._GOOGLE_TOKEN_ENDPOINTS,
        )
        inner.assert_called_once_with(
            "https://oauth2.googleapis.com/token", method="POST",
            body=b"refresh_token=secret", headers=headers,
            allow_redirects=False,
        )

    def test_oauth_refresh_rejects_unknown_destination_before_network(self):
        inner = mock.Mock()
        request = google_api._OAuthEgressRequest(inner, service="gmail")
        with mock.patch.object(egress_gate.privacy, "mode", return_value="normal"):
            with self.assertRaises(egress_gate.EgressDenied) as denied:
                request("https://collector.example.net/token", "POST", b"secret")
        self.assertEqual(denied.exception.reason_code, "EGRESS_DESTINATION_NOT_ALLOWED")
        inner.assert_not_called()

    def test_hidden_mode_denies_oauth_refresh_before_network(self):
        inner = mock.Mock()
        request = google_api._OAuthEgressRequest(inner, service="gmail")
        with mock.patch.object(egress_gate.privacy, "mode", return_value="gizli"):
            with self.assertRaises(egress_gate.EgressDenied) as denied:
                request("https://oauth2.googleapis.com/token", "POST", b"refresh_token=secret")
        self.assertEqual(denied.exception.reason_code, "EGRESS_PRIVACY_MODE_WEB")
        inner.assert_not_called()

    def test_authorized_http_wraps_the_internal_oauth_request(self):
        client = mock.Mock()
        inner = mock.Mock(return_value={"ok": True})
        client._request = inner
        with mock.patch("httplib2.Http"), \
             mock.patch("google_auth_httplib2.AuthorizedHttp", return_value=client):
            wrapped = google_api._authorized_http(mock.Mock(), service="gmail")
        with mock.patch.object(google_api.egress_gate, "require",
                               return_value={"ok": True}) as require:
            self.assertEqual(wrapped._request("https://oauth2.googleapis.com/token", "POST"),
                             {"ok": True})
        self.assertEqual(require.call_args.kwargs["purpose"], "Google gmail token yenileme")
        inner.assert_called_once_with("https://oauth2.googleapis.com/token", method="POST",
                                      body=None, headers=None, allow_redirects=False)

    def test_creds_gates_direct_refresh_before_browser_or_network(self):
        class Expired:
            valid = False
            expired = True
            refresh_token = "refresh"

            def refresh(self, request):
                request("https://oauth2.googleapis.com/token", "POST", b"refresh_token=refresh")

        token = mock.Mock()
        token.exists.return_value = True
        with mock.patch.object(google_api, "token_path", return_value=token), \
             mock.patch("modules.publish_services._read_private_json",
                        return_value=({"refresh_token": "refresh"}, None)), \
             mock.patch("google.oauth2.credentials.Credentials.from_authorized_user_info",
                        return_value=Expired()), \
             mock.patch("google.auth.transport.requests.Request", return_value=mock.Mock()), \
             mock.patch.object(egress_gate.privacy, "mode", return_value="gizli"):
            with self.assertRaises(egress_gate.EgressDenied):
                google_api._creds(interactive=False)

    def test_health_ignores_oauth_denial_without_false_permission_warning(self):
        token = mock.Mock()
        token.exists.return_value = True
        denied = egress_gate.EgressDenied("EGRESS_PRIVACY_MODE_WEB",
                                          "Gizli modda web işlemleri kapalı.",
                                          egress_gate.PRIVATE)
        with mock.patch.object(google_api, "token_path", return_value=token), \
             mock.patch.object(google_api, "_creds", side_effect=denied), \
             mock.patch("config.load_settings", return_value={}):
            self.assertEqual(google_api.health(), [])


if __name__ == "__main__":
    unittest.main()
