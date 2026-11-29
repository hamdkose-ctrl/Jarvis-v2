"""Okuma yolu Outlook'u açmasın: `_inbox(create=False)` ve `unread_summary`."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules import outlook


class SahteIstemci:
    def __init__(self):
        self.get_cagri = 0
        self.create_cagri = 0

    def GetActiveObject(self, *a, **k):
        self.get_cagri += 1
        raise OSError('aktif nesne yok')

    def CreateObject(self, *a, **k):
        self.create_cagri += 1
        return SimpleNamespace()


def _comtypes():
    istemci = SahteIstemci()
    mod = SimpleNamespace(CoInitialize=lambda: None, client=istemci)
    return mod, istemci


class OkuYoluAcmasin(unittest.TestCase):
    def test_create_false_yeni_outlook_baslatmaz(self):
        mod, istemci = _comtypes()
        with patch.dict(sys.modules, {'comtypes': mod, 'comtypes.client': istemci}):
            with self.assertRaises(OSError):
                outlook._inbox(create=False)
        self.assertEqual(istemci.create_cagri, 0)

    def test_create_true_izin_verir(self):
        mod, istemci = _comtypes()
        with patch.dict(sys.modules, {'comtypes': mod, 'comtypes.client': istemci}):
            with self.assertRaises(AttributeError):
                outlook._inbox(create=True)
        self.assertEqual(istemci.create_cagri, 1)

    def test_unread_summary_outlook_baslatmaz(self):
        mod, istemci = _comtypes()
        with patch.dict(sys.modules, {'comtypes': mod, 'comtypes.client': istemci}), \
             patch.object(outlook.sys, 'platform', 'win32'), \
             patch.object(outlook, 'installed', lambda: True), \
             patch.object(outlook, 'running', lambda: True):
            self.assertEqual(outlook.unread_summary(), {})
        self.assertEqual(istemci.create_cagri, 0)


if __name__ == '__main__':
    unittest.main()
