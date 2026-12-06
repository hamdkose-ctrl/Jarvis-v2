"""Live model application checks using the same neutral input as production."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from modules.brain_contracts import (
    Confidence, ContextReference, ConversationRelation, RequestKind, TemporalNeed,
    neutral_observation,
)

OWNER = "hamdi"
RID = "req-understanding-1"


def ref(ident: str, kind: str, **provenance) -> ContextReference:
    return ContextReference(id=ident, kind=kind, source="test", owner=OWNER,
                            provenance=provenance)


class BrainModelIntegrationTests(unittest.TestCase):
    def call(self, text, *, references=()):
        return neutral_observation(owner=OWNER, request_id=RID, text=text,
                                   references=tuple(references))

    def test_canonical_understanding_propagates_model_request_cancellation(self):
        from modules import requests_state
        source = ref("file:rapor", "file", path="C:/Users/hamdi/Documents/rapor.pdf", name="rapor.pdf")
        result = self.call("rapor dosyasını özetle", references=(source,))
        with patch(
            "modules.brain_model_understanding.propose",
            side_effect=requests_state.Cancelled("cancelled"),
        ):
            with self.assertRaises(requests_state.Cancelled):
                from modules.brain_model_understanding import apply_model_understanding
                apply_model_understanding(result, "rapor dosyasını özetle")

    def test_model_file_proposal_is_wired_into_canonical_understanding(self):
        from modules.brain_model_understanding import ProposedAction, UnderstandingProposal
        source = ref('file:rapor', 'file', path='C:/Users/hamdi/Documents/rapor.pdf', name='rapor.pdf')
        proposal = UnderstandingProposal(
            operation='direct_action',
            conversation_relation=ConversationRelation.NEW_REQUEST,
            temporal_need=TemporalNeed.UNSURE,
            confidence=Confidence.MEDIUM,
            actions=(ProposedAction('a1', 'files.read',
                                    {'original_text': 'şu raporu bir incele', 'operation': 'analyze',
                                     'path': 'C:/Users/hamdi/Documents/rapor.pdf'}, (), ()),),
        )
        result = self.call('şu raporu bir incele', references=(source,))
        with patch('modules.brain_model_understanding.propose', return_value=proposal):
            from modules.brain_model_understanding import apply_model_understanding
            result = apply_model_understanding(result, 'şu raporu bir incele')
        self.assertIs(result.request_kind, RequestKind.CAPABILITY)
        self.assertEqual(result.capability_hint, 'files.read')
        self.assertEqual(result.arguments['operation'], 'analyze')

if __name__ == "__main__":
    unittest.main()
