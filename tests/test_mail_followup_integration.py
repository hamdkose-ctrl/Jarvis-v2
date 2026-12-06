import base64
import unittest
from unittest.mock import Mock, patch
from modules import account_tools, llm, task_results
from tests import test_mail_attachments as _fixtures

class MailFollowupIntegrationTests(unittest.TestCase):
    setUp = _fixtures.MailAttachmentTests.setUp
    read = _fixtures.MailAttachmentTests.read

    def test_read_without_attachments_returns_verified_empty_list(self):
        self.messages.get.return_value.execute.side_effect=lambda:{'id':'M1','payload':{'mimeType':'text/plain','body':{'data':'aGVsbG8='}}}
        result=self.read()
        self.assertEqual(result['state'],'done')
        self.assertEqual(result['snapshot']['items'],[])
        self.assertIn('Ek yok.',result['text'])
        self.assertTrue(task_results.verify(result,owner='alice'))
        self.messages.attachments.assert_not_called()
