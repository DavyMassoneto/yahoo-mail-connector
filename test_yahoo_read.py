from unittest import TestCase, main
from unittest.mock import MagicMock, patch

from yahoo_read import inbox, read, search


class YahooReadTests(TestCase):
    def test_opens_inbox_read_only(self):
        with patch("yahoo_read.IMAP4_SSL") as connect:
            client = connect.return_value.__enter__.return_value
            client.select.return_value = ("OK", [b"1"])
            with inbox("owner@yahoo.com", "test-token") as opened:
                self.assertIs(opened, client)
            client.select.assert_called_once_with("INBOX", readonly=True)
            mechanism, respond = client.authenticate.call_args.args
            self.assertEqual(mechanism, "OAUTHBEARER")
            self.assertIn(b"Bearer test-token", respond(b""))

    def test_search_escapes_input_and_returns_headers_only(self):
        client = MagicMock()
        client.uid.side_effect = [
            ("OK", [b"8 3 8 10"]),
            ("OK", [(b"1 (UID 10 BODY[HEADER] {40}", b"Subject: Invoice\r\nFrom: Vendor\r\n\r\n")]),
        ]
        self.assertEqual(search(client, 'recibo "dez"', limit=1)[0].subject, "Invoice")
        self.assertEqual(client.uid.call_args_list[0].args[-1], b'"recibo \\"dez\\""')
        self.assertIn("BODY.PEEK[HEADER.FIELDS", client.uid.call_args_list[1].args[-1])

    def test_search_rejects_control_chars_before_touching_mailbox(self):
        client = MagicMock()
        with self.assertRaises(ValueError):
            search(client, "bad\r\nquery")
        client.uid.assert_not_called()

    def test_reads_plain_text_with_peek(self):
        client = MagicMock()
        client.uid.return_value = ("OK", [(b"1 (UID 3 BODY[] {46}", b"Subject: Receipt\r\n\r\nBody text")])
        self.assertEqual(read(client, 3).text, "Body text")
        client.uid.assert_called_once_with("FETCH", "3", "(UID BODY.PEEK[]<0.262144>)")

    def test_html_only_messages_return_visible_text_without_loading_content(self):
        client = MagicMock()
        mail = (b"Subject: Notification\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
                b"<head><style>CSS</style></head><p>Senha &amp; conta</p>"
                b"<script>not mail</script><img src='https://example.com/pixel'><div>Yahoo</div>")
        client.uid.return_value = ("OK", [(b"1 (UID 3 BODY[]<0> {150}", mail)])
        message = read(client, 3)
        self.assertEqual(message.text, "Senha & conta\nYahoo")
        client.uid.assert_called_once_with("FETCH", "3", "(UID BODY.PEEK[]<0.262144>)")

    def test_deleted_message_does_not_return_a_different_message(self):
        client = MagicMock()
        client.uid.return_value = ("OK", [None])
        self.assertIsNone(read(client, 3))

    def test_provider_error_does_not_echo_raw_server_response(self):
        client = MagicMock()
        client.uid.return_value = ("NO", [b"server data"])
        with self.assertRaisesRegex(RuntimeError, "^Yahoo could not search the inbox"):
            search(client, "recibo")


if __name__ == "__main__":
    main()
