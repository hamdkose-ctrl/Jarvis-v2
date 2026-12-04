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


if __name__ == "__main__":
    unittest.main()
