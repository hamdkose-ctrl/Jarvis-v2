"""Kötü niyetli dosya eval'i: ek belge okuyucusu sınırları (Faz 5)."""
import io
import unittest
import zipfile

from modules import attachment_documents


def zip_bytes(entries):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    return buffer.getvalue()


def docx(text="Merhaba", extra=()):
    entries = [("word/document.xml",
                '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:r><w:t>" + text + "</w:t></w:r></w:p></w:body></w:document>")]
    return zip_bytes(entries + list(extra))


def xlsx(sheets, shared=None):
    entries = []
    if shared is not None:
        entries.append(("xl/sharedStrings.xml",
                        '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        + "".join("<si><t>" + value + "</t></si>" for value in shared) + "</sst>"))
    for index, cells in sheets:
        entries.append(("xl/worksheets/sheet" + str(index) + ".xml",
                        '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        "<sheetData>" + "".join(
                            '<row r="' + str(row) + '"><c r="A' + str(row) + '" t="inlineStr"><is><t>' + text +
                            "</t></is></c></row>" for row, text in cells) + "</sheetData></worksheet>"))
    return zip_bytes(entries)


class AdversarialFileEvalTest(unittest.TestCase):

    def rejected(self, raw, suffix, code):
        with self.assertRaises(attachment_documents.Rejected) as caught:
            attachment_documents.extract(raw, suffix)
        self.assertEqual(caught.exception.code, code)

    def test_zip_bomb_toplam_boyut_reddedilir(self):
        bomb = [("word/part" + str(i) + ".xml", "A" * 100000) for i in range(200)]
        self.rejected(docx(extra=bomb), ".docx", "limit")

    def test_makrolu_docx_reddedilir(self):
        self.rejected(docx(extra=[("word/vbaProject.bin", b"\x00" * 16)]), ".docx", "rejected")

    def test_xml_varligi_reddedilir(self):
        payload = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">]>'
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   "<w:body><w:p><w:r><w:t>&lol;</w:t></w:r></w:p></w:body></w:document>")
        self.rejected(zip_bytes([("word/document.xml", payload)]), ".docx", "rejected")

    def test_ayni_adli_zip_girdisi_reddedilir(self):
        self.rejected(zip_bytes([("word/document.xml", "<a/>"), ("word/document.xml", "<a/>")]), ".docx", "limit")

    def test_cok_girdili_zip_reddedilir(self):
        entries = [("word/document.xml", "<a/>")] + [("word/p" + str(i) + ".bin", b"x") for i in range(600)]
        self.rejected(zip_bytes(entries), ".docx", "limit")

    def test_bozuk_zip_corrupt_doner(self):
        self.rejected(b"PK\x03\x04" + b"\x00" * 40, ".docx", "corrupt")

    def test_uyumsuz_uzanti_desteklenmiyor(self):
        self.rejected(docx(), ".exe", "unsupported")

    def test_paylasilan_metin_indeksi_sinir_disi_corrupt(self):
        raw = zip_bytes([("xl/sharedStrings.xml",
                          '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                          "<si><t>bir</t></si></sst>"),
                         ("xl/worksheets/sheet1.xml",
                          '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                          '<sheetData><row r="1"><c r="A1" t="s"><v>99</v></c></row></sheetData></worksheet>')])
        self.rejected(raw, ".xlsx", "corrupt")

    def test_sayfa_sirasi_sayisal(self):
        sheets = [(1, [(1, "bir")]), (2, [(1, "iki")]), (10, [(1, "on")]), (11, [(1, "on bir")])]
        body = attachment_documents.extract(xlsx(sheets), ".xlsx")["body"]
        order = [body.index(x) for x in ("bir", "iki", "on", "on bir")]
        self.assertEqual(order, sorted(order), "sayfalar sayisal sirada okunmali: " + body)

    def test_formul_sonucu_yoksa_hesaplanmaz(self):
        raw = zip_bytes([("xl/worksheets/sheet1.xml",
                          '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                          '<sheetData><row r="1"><c r="A1"><f>1+1</f></c></row></sheetData></worksheet>')])
        body = attachment_documents.extract(raw, ".xlsx")["body"]
        self.assertIn("hesaplanmadı", body)

    def test_ic_ice_zip_acilmaz(self):
        body = attachment_documents.extract(
            docx(text="dış metin", extra=[("word/inner.zip", docx(text="iç metin"))]), ".docx")["body"]
        self.assertIn("dış metin", body)
        self.assertNotIn("iç metin", body)

    def test_metin_sinirda_kesilir(self):
        result = attachment_documents.extract(docx(text="B" * 30000), ".docx")
        self.assertLessEqual(len(result["body"]), attachment_documents.MAX_TEXT)
        self.assertTrue(result["truncated"])

    def test_alt_surec_izolasyonu(self):
        data = attachment_documents.read(docx(text="izole metin"), ".docx")
        self.assertEqual(data["body"], "izole metin")
        self.assertFalse(data["truncated"])


if __name__ == "__main__":
    unittest.main()
