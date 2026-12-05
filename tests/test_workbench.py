"""Belge masası: belgeden tablo, Excel/CSV birleştirme-gruplama, çıktı dosyası ve yeni sürüm."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from modules import brain_core_map, workbench


def _xlsx(path, rows):
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(r)
    wb.save(path)


def _read_xlsx(path):
    from openpyxl import load_workbook
    wb = load_workbook(path)
    try:
        return {ws.title: [[c.value for c in r] for r in ws.iter_rows()] for ws in wb.worksheets}, wb
    finally:
        wb.close()


class NumberAndTextTests(unittest.TestCase):
    def test_turkish_and_english_numbers(self):
        cases = {"1.234,56": 1234.56, "1.234": 1234, "12,5": 12.5, "12.5": 12.5, "1,234,567": 1234567,
                 "1.234.567": 1234567, "0.125": 0.125, "250 TL": 250, "-3": -3, "abc": None, "": None, "12.": None, 7: 7}
        for text, expected in cases.items():
            self.assertEqual(workbench.tr_number(text), expected, text)

    def test_excel_cell_types_only_unambiguous_values(self):
        from datetime import date
        self.assertEqual(workbench.excel_cell('1.234,56'), 1234.56)
        self.assertEqual(workbench.excel_cell('1.234'), 1234)
        self.assertEqual(workbench.excel_cell('1.234.567'), 1234567)
        self.assertEqual(workbench.excel_cell('2026-02-03'), date(2026, 2, 3))
        self.assertEqual(workbench.excel_cell('03.02.2026'), date(2026, 2, 3))
        self.assertEqual(workbench.excel_cell('00123'), '00123')
        self.assertEqual(workbench.excel_cell('12.5.3'), '12.5.3')
        self.assertEqual(workbench.excel_cell('=SUM(A1:A2)'), '=SUM(A1:A2)')

    def test_units_and_turkish_case(self):
        self.assertEqual(workbench.norm_text(" Ad. "), "adet")
        self.assertEqual(workbench.norm_text("MT"), "m")
        self.assertEqual(workbench.norm_text("IŞIK  Vİda"), "ışık vida")

    def test_intent_needs_a_table_request(self):
        self.assertTrue(workbench.wants("önemli yerleri excelde bir tablo yap"))
        self.assertTrue(workbench.wants("iki şartnameyi karşılaştır"))
        self.assertFalse(workbench.wants("tablodaki değer ne anlama geliyor"))
        self.assertTrue(workbench.wants("bu iki pdf'i birleştir", ["a.pdf", "b.pdf"]))
        self.assertFalse(workbench.wants("bu iki pdf'teki tekrarları sil", ["a.pdf", "b.pdf"]))
        self.assertTrue(workbench.wants("bunları birleştir", ["a.xlsx", "b.csv"]))
        self.assertEqual(workbench.output_ext("word'de tablo yap"), ".docx")
        self.assertEqual(workbench.output_ext("pdf olarak tablo ver"), ".pdf")
        self.assertEqual(workbench.output_ext("tablo yap"), ".xlsx")


class TableOperationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        _xlsx(self.tmp / "a.xlsx", [["Malzeme", "Birim", "Tutar"], ["Vida M8", "ad", "1.250,50"], ["Kablo", "mt", 100],
                                    ["Vida M8", "Adet", 10], [None, None, None], ["Vida M 8", "adet", 5]])
        (self.tmp / "b.csv").write_text("malzeme;birim;tutar\nKablo;m;50\nkablo;M;50\n", encoding="utf-8")

    def tables(self):
        return [(p, *workbench.load_table(self.tmp / p)) for p in ("a.xlsx", "b.csv")]

    def run_both(self, steps):
        with_pandas = workbench.run_steps(steps, self.tables())
        with patch.object(workbench, "_pandas", return_value=None):
            plain = workbench.run_steps(steps, self.tables())
        return with_pandas, plain

    def test_load_table_skips_blank_rows_and_reads_csv(self):
        header, rows = workbench.load_table(self.tmp / "a.xlsx")
        self.assertEqual(header, ["Malzeme", "Birim", "Tutar"])
        self.assertEqual(len(rows), 4)
        header, rows = workbench.load_table(self.tmp / "b.csv")
        self.assertEqual(rows[0], {"malzeme": "Kablo", "birim": "m", "tutar": "50"})

    def test_merge_maps_same_headers_and_records_source(self):
        header, rows = workbench.op_merge(self.tables())
        self.assertEqual(header, ["Malzeme", "Birim", "Tutar", "Kaynak dosya"])
        self.assertEqual(rows[-1], {"Malzeme": "kablo", "Birim": "M", "Tutar": "50", "Kaynak dosya": "b.csv"})

    def test_group_sum_is_computed_by_code_with_and_without_pandas(self):
        for header, rows in self.run_both([{"op": "merge"}, {"op": "group_sum", "by": ["malzeme", "birim"], "sum": ["tutar"]}]):
            self.assertEqual(header, ["Malzeme", "Birim", "Tutar"])
            self.assertEqual(rows, [{"Malzeme": "Vida M8", "Birim": "ad", "Tutar": 1260.5},
                                    {"Malzeme": "Kablo", "Birim": "mt", "Tutar": 200},
                                    {"Malzeme": "Vida M 8", "Birim": "adet", "Tutar": 5}])

    def test_dedupe_uses_normalized_values(self):
        for header, rows in self.run_both([{"op": "merge"}, {"op": "dedupe", "columns": ["Malzeme", "Birim", "Tutar"]}]):
            self.assertEqual([r["Malzeme"] for r in rows], ["Vida M8", "Kablo", "Vida M8", "Vida M 8", "Kablo"])

    def test_join_columns_and_unknown_column(self):
        header, rows = workbench.op_join_columns(*workbench.load_table(self.tmp / "a.xlsx"), ["Malzeme", "Birim"], "Kalem", " / ")
        self.assertEqual(rows[0]["Kalem"], "Vida M8 / ad")
        with self.assertRaisesRegex(ValueError, "Fiyat"):
            workbench.op_group_sum(header, rows, ["Malzeme"], ["Fiyat"])

    def test_text_in_sum_column_is_refused(self):
        header, rows = workbench.load_table(self.tmp / "a.xlsx")
        rows[0]["Tutar"] = "yok"
        with self.assertRaisesRegex(ValueError, "sayı olmayan"):
            workbench.op_group_sum(header, rows, ["Malzeme"], ["Tutar"])

    def test_similar_items_are_listed_not_merged(self):
        pairs = workbench.similar_items(["Malzeme"], [{"Malzeme": "Vida M8"}, {"Malzeme": "Vida M 8"}, {"Malzeme": "Kablo"}])
        self.assertEqual(pairs, [["Malzeme", "Vida M8", "Vida M 8"]])

    def test_plan_rejects_operations_outside_the_whitelist(self):
        with patch.object(workbench.llm, "ask", return_value='{"steps":[{"op":"eval","code":"x"}]}'):
            with self.assertRaisesRegex(ValueError, "Desteklenmeyen"):
                workbench.plan_steps("topla", self.tables())
        with patch.object(workbench.llm, "ask", return_value='{"steps":[{"op":"dedupe"}]}'):
            self.assertEqual(workbench.plan_steps("tekrar edenleri sil", self.tables())[0], {"op": "merge"})

    def test_explicit_merge_and_dedupe_use_existing_calculation_without_model(self):
        from modules import nxapi
        a=self.tmp/'a.xlsx'; b=self.tmp/'b.csv'
        before=(a.read_bytes(),b.read_bytes())
        with patch.object(workbench.llm,'ask',side_effect=AssertionError('explicit operation must not call model')), patch.object(nxapi,'invalidate_file_inventory') as invalidate:
            merged=workbench.handle('hamdi',[str(a),str(b)],'Tabloları birleştir',typed_operation='merge')
            deduped=workbench.handle('hamdi',[str(b)],'Tekrar eden satırları temizle',typed_operation='dedupe')
        self.assertEqual(invalidate.call_count,2)
        self.assertIn(str(self.tmp/'a_birlesik.xlsx'),merged)
        self.assertIn(str(self.tmp/'b_tekrarsiz.xlsx'),deduped)
        self.assertEqual(len(_read_xlsx(self.tmp/'a_birlesik.xlsx')[0]['Sonuç']),7)
        self.assertEqual(len(_read_xlsx(self.tmp/'b_tekrarsiz.xlsx')[0]['Sonuç']),2)
        self.assertIn('1 tekrar eden satır çıkarıldı', deduped)
        self.assertEqual((a.read_bytes(),b.read_bytes()),before)

    def test_explicit_dedupe_columns_and_group_run_without_model(self):
        from modules import nxapi
        a=self.tmp/'a.xlsx'
        before=a.read_bytes()
        with patch.object(workbench.llm,'ask',side_effect=AssertionError('no model planning')),patch.object(nxapi,'invalidate_file_inventory'):
            workbench.handle('hamdi',[str(a)],'Tekrarları temizle',typed_operation='dedupe',typed_parameters={'columns':['Malzeme']})
            workbench.handle('hamdi',[str(a)],'Grupla',typed_operation='group_sum',typed_parameters={'by':['Malzeme'],'sum':['Tutar']})
            with self.assertRaisesRegex(ValueError,'Sütun bulunamadı'):
                workbench.handle('hamdi',[str(a)],'Tekrarları temizle',typed_operation='dedupe',typed_parameters={'columns':['Malzem']})
        rows=_read_xlsx(self.tmp/'a_tekrarsiz.xlsx')[0]['Sonuç']
        self.assertEqual([r[0] for r in rows[1:]],['Vida M8','Kablo','Vida M 8'])
        grouped=_read_xlsx(self.tmp/'a_grup_toplam.xlsx')[0]['Sonuç']
        self.assertEqual(grouped[1],['Vida M8',1260.5])
        self.assertEqual(a.read_bytes(),before)

    def test_merge_preserves_source_named_user_column_and_dedupe_uses_it(self):
        tables=[
            ('a.xlsx',['Kaynak dosya','Tutar'],[{'Kaynak dosya':'A','Tutar':10}]),
            ('b.xlsx',['kaynak dosya','Tutar'],[{'kaynak dosya':'B','Tutar':10},{'kaynak dosya':'A','Tutar':10}]),
        ]
        for fallback in (False,True):
            with patch.object(workbench,'_pandas',return_value=None) if fallback else __import__('contextlib').nullcontext():
                header,rows=workbench.run_steps([{'op':'merge'},{'op':'dedupe'}],tables)
                self.assertEqual(header,['Kaynak dosya','Tutar','Kaynak dosya (2)'])
                self.assertEqual([r['Kaynak dosya'] for r in rows],['A','B'])
                self.assertEqual([r['Kaynak dosya (2)'] for r in rows],['a.xlsx','b.xlsx'])
                single_header,single_rows=workbench.run_steps([{'op':'dedupe'}],[('x.xlsx',['Kaynak dosya','Tutar'],[{'Kaynak dosya':'A','Tutar':10},{'Kaynak dosya':'B','Tutar':10}])])
                self.assertEqual(len(single_rows),2)

    def test_group_temporary_key_cannot_overwrite_real_column(self):
        table=('x.xlsx',['Malzeme','__k0'],[{'Malzeme':'A','__k0':10},{'Malzeme':'A','__k0':20}])
        steps=[{'op':'group_sum','by':['Malzeme'],'sum':['__k0']}]
        self.assertEqual(workbench.run_steps(steps,[table]),(['Malzeme','__k0'],[{'Malzeme':'A','__k0':30}]))
        with patch.object(workbench,'_pandas',return_value=None):
            self.assertEqual(workbench.run_steps(steps,[table]),(['Malzeme','__k0'],[{'Malzeme':'A','__k0':30}]))

    def test_load_table_preserves_normalized_duplicate_headers(self):
        p=self.tmp/'duplicate-headers.xlsx'
        _xlsx(p,[['Tutar','tutar'],[10,20]])
        header,rows=workbench.load_table(p)
        self.assertEqual(header,['Tutar','tutar 2'])
        self.assertEqual(rows,[{'Tutar':10,'tutar 2':20}])

    def test_workbench_cancel_before_publish_leaves_no_output(self):
        from modules import requests_state
        output=self.tmp/'cancelled.xlsx'
        with patch.object(requests_state,'check',side_effect=requests_state.Cancelled('cancelled')):
            with self.assertRaises(requests_state.Cancelled):
                workbench.write_output(output,'Cancelled',[('Sheet1',[['header'],['value']])])
        self.assertFalse(output.exists())
        self.assertEqual(list(self.tmp.glob('.jarvis-table-*')),[])

    def test_explicit_group_and_join_use_exact_columns_without_model(self):
        a=self.tmp/'a.xlsx'
        with patch.object(workbench.llm,'ask',side_effect=AssertionError('explicit columns must not call model')):
            workbench.handle('hamdi',[str(a)],'grupla ve topla',typed_operation='group_sum',typed_parameters={'by':['Malzeme'],'sum':['Tutar']})
            workbench.handle('hamdi',[str(a)],'sütunları birleştir',typed_operation='join_columns',typed_parameters={'columns':['Malzeme','Birim'],'name':'Kalem'})
            with self.assertRaisesRegex(ValueError,'Sütun bulunamadı'):
                workbench.handle('hamdi',[str(a)],'grupla',typed_operation='group_sum',typed_parameters={'by':['Malzem'],'sum':['Tutar']})
            with self.assertRaisesRegex(ValueError,'ezemez'):
                workbench.handle('hamdi',[str(a)],'birleştir',typed_operation='join_columns',typed_parameters={'columns':['Malzeme','Birim'],'name':'Malzeme'})
        self.assertEqual(_read_xlsx(self.tmp/'a_grup_toplam.xlsx')[0]['Sonuç'][1],['Vida M8',1260.5])
        self.assertEqual(_read_xlsx(self.tmp/'a_sutunlar.xlsx')[0]['Sonuç'][1][-1],'Vida M8 ad')

    def test_handle_writes_a_new_excel_with_preview_and_check_sheet(self):
        plan = json.dumps({"steps": [{"op": "merge"}, {"op": "group_sum", "by": ["Malzeme"], "sum": ["Tutar"]}]})
        before = (self.tmp / "a.xlsx").read_bytes()
        with patch.object(workbench.llm, "ask", return_value=plan):
            answer = workbench.handle("hamdi", [str(self.tmp / "a.xlsx"), str(self.tmp / "b.csv")], "malzemeye göre topla")
        out = self.tmp / "a_grup_toplam.xlsx"
        self.assertIn(str(out), answer)
        self.assertIn("| Vida M8 | 1260.5 |", answer)
        self.assertIn("Kontrol et", answer)
        self.assertEqual((self.tmp / "a.xlsx").read_bytes(), before)
        sheets, _ = _read_xlsx(out)
        self.assertEqual(sheets["Sonuç"][1], ["Vida M8", 1260.5])
        self.assertEqual(sheets["Kontrol et"][1], ["Malzeme", "Vida M8", "Vida M 8"])
        with patch.object(workbench.llm, "ask", return_value=plan):
            workbench.handle("hamdi", [str(self.tmp / "a.xlsx"), str(self.tmp / "b.csv")], "malzemeye göre topla")
        self.assertTrue((self.tmp / "a_grup_toplam_2.xlsx").exists())


class DocumentTableTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pdf = self.tmp / "sartname.pdf"
        self.pdf.write_bytes(b"%PDF-1.4")
        self.text = "Teslim süresi 45 gündür.\fGeçici teminat %3 oranındadır. Ceza günlük 1.500 TL."
        workbench._LAST.clear()

    def answer(self, *rows):
        return json.dumps({"rows": [{"cells": list(r[:-1]), "kaynak": r[-1]} for r in rows]}, ensure_ascii=False)

    def test_rows_are_checked_against_the_source_and_formulas_stay_text(self):
        reply = self.answer(["Teslim", "Süre", "45 gün", "sayfa 1"], ["Ceza", "Günlük ceza", "2.500 TL", "sayfa 2"],
                            ["=HYPERLINK(\"x\")", "Kötü", "", "sayfa 2"])
        with patch.object(workbench.docs, "read_document", return_value=self.text) as read, \
             patch.object(workbench.llm, "ask", return_value=reply) as ask:
            answer = workbench.handle("hamdi", [str(self.pdf)], "önemli yerleri excelde tablo yap")
        read.assert_called_once_with(str(self.pdf), keep_pages=True, cache=True)
        self.assertEqual(ask.call_count, 1)
        self.assertIn("[sayfa 2]", ask.call_args.args[0])
        self.assertIn("1 satırdaki", answer)
        sheets, wb = _read_xlsx(self.tmp / "sartname_tablo.xlsx")
        rows = sheets["Tablo"]
        self.assertEqual(rows[0], ["Konu", "Önemli husus", "Değer / süre / tutar"])
        evidence = sheets["Kaynak ve Kontrol"]
        self.assertEqual(evidence[0], ["Kaynak", "Kontrol"])
        self.assertIn("2.500", str(evidence[2]))
        self.assertEqual(wb["Tablo"]["A4"].data_type, "s")

    def test_compare_two_documents_is_a_real_two_source_table(self):
        a=self.tmp/'a.pdf';b=self.tmp/'b.pdf'
        a.write_bytes(b'%PDF-1.4');b.write_bytes(b'%PDF-1.4')
        reply=json.dumps({'rows':[{'konu':'Teslim','a':'45 gün','b':'60 gün','fark':'Farklı','kaynak_a':'[sayfa 1]','kaynak_b':'[sayfa 2]'}]},ensure_ascii=False)
        with patch.object(workbench.docs,'read_document',side_effect=lambda path,**kwargs: 'Teslim süresi 45 gündür.' if path==str(a) else 'Teslim süresi 60 gündür.'), \
             patch.object(workbench.llm,'ask',return_value=reply) as ask:
            answer=workbench.handle('hamdi',[str(a),str(b)],'iki belgeyi karşılaştır',typed_operation='compare')
        self.assertIn('karşılaştırıldı',answer)
        self.assertEqual(ask.call_count,1)
        self.assertIn('Belge A: a.pdf',ask.call_args.args[0])
        self.assertIn('Belge B: b.pdf',ask.call_args.args[0])
        sheets,_=_read_xlsx(self.tmp/'a_karsilastirma.xlsx')
        rows=sheets['Karşılaştırma']
        self.assertEqual(rows[0],['Konu','a.pdf (A)','b.pdf (B)','Fark','Kaynak A','Kaynak B'])
        self.assertEqual(rows[1],['Teslim','45 gün','60 gün','Farklı','[sayfa 1]','[sayfa 2]'])

    def test_excel_output_stores_real_dates_and_numbers(self):
        from datetime import datetime
        destination=self.tmp/'tipler.xlsx'
        workbench.write_output(destination,'Tipler',[('Tipler',[['Tarih','Tutar'],['03.02.2026','1.234,56'],['00123','12.5.3']])])
        sheets,_=_read_xlsx(destination)
        rows=sheets['Tipler']
        self.assertEqual(rows[1][0],datetime(2026,2,3))
        self.assertEqual(rows[1][1],1234.56)
        self.assertEqual(rows[2][0],'00123')
        self.assertEqual(rows[2][1],'12.5.3')

    def test_pdf_merge_writes_new_file_and_preserves_sources(self):
        from pypdf import PdfReader, PdfWriter
        sources=[]
        for name,pages in (('bir.pdf',2),('iki.pdf',1)):
            path=self.tmp/name
            writer=PdfWriter()
            for _ in range(pages):
                writer.add_blank_page(width=200,height=200)
            with path.open('wb') as stream:
                writer.write(stream)
            sources.append(path)
        before=[path.read_bytes() for path in sources]
        with patch('modules.nxapi.allowed',side_effect=lambda raw: Path(raw)):
            answer=workbench.handle('hamdi',[str(path) for path in sources],'Bu iki PDF dosyasını birleştir')
        self.assertIn('2 PDF, 3 sayfa',answer)
        output=self.tmp/'bir_birlesik.pdf'
        self.assertEqual(len(PdfReader(str(output)).pages),3)
        self.assertEqual([path.read_bytes() for path in sources],before)

    def test_custom_columns_word_output_and_followup_version(self):
        reply = self.answer(["Teslim süresi", "45 gün", "sayfa 1"])
        with patch.object(workbench.docs, "read_document", return_value=self.text), \
             patch.object(workbench.llm, "ask", return_value=reply) as ask, \
             patch("modules.nxapi.allowed",
                   side_effect=lambda path: self.pdf if path == str(self.pdf) else None):
            workbench.handle("hamdi", [str(self.pdf)], "tablo yap sütunlar: Madde, Değer")
            self.assertIn('["Madde", "Değer"]', ask.call_args.args[0])
            self.assertFalse(hasattr(workbench, "followup"))
            self.assertIsNone(workbench.snapshot_digest("ebru"))
            digest = workbench.snapshot_digest("hamdi")
            self.assertEqual(len(digest), 64)
            answer = workbench.followup_typed(
                "hamdi", "tabloyu word olarak ver, açıklama sütunu ekle",
                expected_digest=digest, fmt=".docx")
        self.assertTrue((self.tmp / "sartname_tablo.xlsx").exists())
        self.assertIn(str(self.tmp / "sartname_tablo.docx"), answer)
        self.assertIn("Ek istek: tabloyu word", ask.call_args.args[0])
        current_digest = workbench.snapshot_digest("hamdi")
        workbench._LAST["hamdi"]["at"] -= workbench.FOLLOW_SECONDS + 1
        self.assertIsNone(workbench.snapshot_digest("hamdi"))
        self.assertIn(
            "süresi doldu",
            workbench.followup_typed(
                "hamdi", "tutar sütunu ekle", expected_digest=current_digest))

    def test_long_document_is_capped_with_a_note(self):
        long_text = "\f".join(f"Madde {i}: " + "x" * 11000 for i in range(20))
        with patch.object(workbench.docs, "read_document", return_value=long_text), \
             patch.object(workbench.llm, "ask", return_value=self.answer(["a", "b", "c", "sayfa 1"])) as ask:
            answer = workbench.handle("hamdi", [str(self.pdf)], "önemli yerleri tablo yap")
        self.assertEqual(ask.call_count, workbench.MAX_CALLS)
        self.assertIn("yalnız ilk 12 bölüm", answer)

    def test_scanned_or_empty_document_and_nothing_found(self):
        with patch.object(workbench.docs, "read_document", return_value="  "):
            with self.assertRaisesRegex(ValueError, "taranmış"):
                workbench.handle("hamdi", [str(self.pdf)], "tablo yap")
        with patch.object(workbench.docs, "read_document", return_value=self.text), \
             patch.object(workbench.llm, "ask", return_value="cevap yok"):
            with self.assertRaisesRegex(ValueError, "bulamadım"):
                workbench.handle("hamdi", [str(self.pdf)], "tablo yap")


class WorkbenchPhysicalClaimTests(unittest.TestCase):
    def setUp(self):
        from modules import file_resource_guard
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        patch_root = patch.object(
            file_resource_guard, '_FILE_EFFECT_CLAIM_ROOT',
            self.folder / 'same-os-account' / 'claims',
        )
        patch_root.start()
        self.addCleanup(patch_root.stop)

    def test_preexisting_workbook_is_never_replaced_after_unique_name_selection(self):
        output = self.folder / 'valuable.xlsx'
        output.write_bytes(b'original user bytes')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            workbench.write_output(output, 'Claimed', [('Sheet1', [['a'], ['b']])])
        self.assertEqual(output.read_bytes(), b'original user bytes')
        self.assertEqual(list(self.folder.glob('.jarvis-table-*')), [])

    def test_competing_physical_claim_blocks_workbook_write_before_conversion(self):
        from modules import file_resource_guard, resource_leases, conversion
        output = self.folder / 'claimed.xlsx'
        with file_resource_guard.claim_paths(output):
            with patch.object(conversion, 'write_content') as writer:
                with self.assertRaises(resource_leases.LeaseConflict):
                    workbench.write_output(output, 'Claimed', [('Sheet1', [['a']])])
                writer.assert_not_called()
        self.assertFalse(output.exists())

    def test_workbook_is_published_atomically_without_replace(self):
        from modules import file_resource_guard, resource_leases
        output = self.folder / 'fresh.xlsx'
        workbench.write_output(output, 'Ready', [('Sheet1', [['header'], ['value']])])
        self.assertTrue(output.exists())
        from openpyxl import load_workbook
        workbook = load_workbook(output)
        try:
            self.assertEqual(workbook.active['A2'].value, 'value')
        finally:
            workbook.close()
        with self.assertRaises(resource_leases.LeaseConflict):
            workbench.write_output(output, 'Overwrite', [('Sheet1', [['new']])])
        workbook = load_workbook(output)
        try:
            self.assertEqual(workbook.active['A2'].value, 'value')
        finally:
            workbook.close()


class FileCommandTests(unittest.TestCase):
    def runtime(self):
        import re
        return SimpleNamespace(_FILE_CMD=re.compile(r'^((?:"[^"]{4,400}"\s+){1,10})(.+)$'), _tr_lower=str.lower, re=re,
                               _IMG_EXT=(".png",), profile=SimpleNamespace(slug="hamdi"),
                               tr=SimpleNamespace(target_from_command=lambda a: None))

    def test_several_files_go_to_the_workbench_together(self):
        from modules import main_documents, nxapi
        tmp = Path(tempfile.mkdtemp())
        a, b = tmp / "a.pdf", tmp / "b.docx"
        a.write_bytes(b"x")
        b.write_bytes(b"x")
        with patch.object(nxapi, "allowed", side_effect=lambda p: Path(p)), \
             patch.object(workbench, "handle", return_value="Hazır") as handle:
            self.assertEqual(main_documents._file_command(self.runtime(), f'"{a}" "{b}" iki şartnameyi karşılaştır'), "Hazır")
        handle.assert_called_once_with("hamdi", [str(a), str(b)], "iki şartnameyi karşılaştır")

    def test_quoted_path_ui_does_not_turn_negative_words_into_effects(self):
        from modules import main_documents, nxapi, filesend
        runtime = self.runtime()
        for command in (
            '"C:/Docs/report.pdf" telefonuma gönderme',
            '"C:/Docs/report.pdf" telefonuma gönder, ama silme',
            '"C:/Docs/report.pdf" dosyasını dönüştürme',
            '"C:/Docs/report.pdf" dosyasını görselleştirme',
            '"C:/Docs/report.pdf" telefonuma gönder?',
            '"C:/Docs/report.pdf" telefonuma gönder ne demek?',
        ):
            with self.subTest(command=command), \
                 patch.object(nxapi, "allowed",
                              side_effect=AssertionError("untrusted file path opened")) as allowed, \
                 patch.object(filesend, "send",
                              side_effect=AssertionError("negative send executed")) as send:
                self.assertFalse(
                    main_documents.explicit_ui_file_command(command, runtime._FILE_CMD))
                self.assertIsNone(main_documents._file_command(runtime, command))
                allowed.assert_not_called()
                send.assert_not_called()

    def test_quoted_path_ui_accepts_only_known_positive_whole_actions(self):
        from modules import main_documents
        runtime = self.runtime()
        for action in ("özetle", "yerel OCR ile oku", "dosyasını Türkçeye çevir",
                       "dosyasını görselleştir", "pdf'e dönüştür", "telefonuma gönder",
                       "iki şartnameyi karşılaştır", "tablo yap"):
            with self.subTest(action=action):
                self.assertTrue(main_documents.explicit_ui_file_command(
                    f'"C:/Docs/report.pdf" {action}', runtime._FILE_CMD))

    def test_typed_file_selection_keeps_paths_without_lexical_reparse(self):
        from modules import main_documents, nxapi, requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.pdf';b=Path(folder)/'b.docx'
            a.write_bytes(b'a');b.write_bytes(b'b')
            runtime=self.runtime()
            with patch.object(nxapi,'allowed',side_effect=lambda p:Path(p)), patch.object(requests_state,'check'), patch.object(workbench,'handle',return_value='Hazır') as handle, patch.object(main_documents,'explicit_ui_file_command',side_effect=AssertionError('lexical routing used')):
                selected=brain_core_map.file_selection('compare',[str(a),str(b)])
                self.assertEqual(main_documents.execute_file_selection(runtime,selected),'Hazır')
                handle.assert_called_once_with('hamdi',[str(a),str(b)],'dosyalarını karşılaştır')
                b.unlink()
                with self.assertRaises(ValueError):main_documents.execute_file_selection(runtime,selected)
                self.assertEqual(handle.call_count,1)

    def test_file_panel_mutation_executes_only_existing_typed_executor(self):
        from modules import main_documents, nxapi, requests_state, file_ops
        runtime=self.runtime()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'a.txt';path.write_text('test',encoding='utf8')
            with patch.object(nxapi,'allowed',return_value=path),patch.object(requests_state,'check'),patch.object(file_ops,'execute_typed',return_value='executor result') as execute:
                selection=brain_core_map.file_mutation('rename',[str(path)],name='new.txt')
                self.assertEqual(main_documents.execute_file_selection(runtime,selection),'executor result')
                execute.assert_called_once_with('rename',owner=runtime.profile.slug,path=str(path),folder='',name='new.txt',content='')
                with self.assertRaises(ValueError):brain_core_map.file_mutation('rename',[str(path),str(path)],name='x')
                with self.assertRaises(ValueError):brain_core_map.file_mutation('create',[],folder='resimler',name='x')
                with self.assertRaises(ValueError):brain_core_map.file_mutation('undo',[],content='unexpected')
                path.unlink()
                with self.assertRaises(ValueError):main_documents.execute_file_selection(runtime,selection)
                execute.assert_called_once()

    def test_file_panel_workbench_uses_exact_paths_and_rejects_wrong_formats(self):
        from modules import main_documents,nxapi,requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.xlsx'; b=Path(folder)/'b.csv'; pdf=Path(folder)/'scan.pdf'
            for p in (a,b,pdf):p.write_bytes(b'x')
            with patch.object(nxapi,'allowed',side_effect=lambda p:Path(p)),patch.object(requests_state,'check'),patch.object(workbench,'handle',return_value='Hazır') as handle:
                selected=brain_core_map.file_selection('merge',[str(a),str(b)])
                self.assertEqual(main_documents.execute_file_selection(self.runtime(),selected),'Hazır')
                handle.assert_called_once_with('hamdi',[str(a),str(b)],'Tabloları birleştir',typed_operation='merge')
                for operation,paths in [('merge',[str(a)]),('dedupe',[str(pdf)]),('ocr',[str(a)]),('table',[str(a),str(a)])]:
                    with self.subTest(operation=operation),self.assertRaises(ValueError):
                        brain_core_map.file_selection(operation,paths)
                self.assertEqual(brain_core_map.file_selection('ocr',[str(pdf)])['paths'],[str(pdf)])

    def test_selected_document_question_is_data_not_an_effect_command(self):
        from modules import main_documents,nxapi,requests_state
        from unittest.mock import Mock
        runtime=self.runtime()
        runtime.docs=SimpleNamespace(insights=Mock(return_value='cevap'))
        runtime.kb=SimpleNamespace(remember=Mock())
        session=SimpleNamespace(last_doc=None)
        runtime._session=lambda:session
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.txt';a.write_text('test',encoding='utf8')
            question='Telefonuma gönder ifadesi ne demek?'
            with patch.object(nxapi,'allowed',return_value=a),patch.object(requests_state,'check'),patch.object(main_documents,'_execute_file_paths',side_effect=AssertionError('effect routing used')):
                selected=brain_core_map.file_selection('ask',[str(a)],{'question':question})
                self.assertEqual(main_documents.execute_file_selection(runtime,selected),'cevap')
                runtime.docs.insights.assert_called_once_with(str(a),question)
                self.assertEqual(session.last_doc,('cevap',str(a),'analiz'))

    def test_explicit_workbench_options_survive_queue_validation(self):
        from modules import main_documents,nxapi,requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.csv';a.write_text('A,B',encoding='utf8')
            options={'format':'.docx','by':['A'],'sum':['B']}
            with patch.object(nxapi,'allowed',return_value=a),patch.object(requests_state,'check'),patch.object(workbench,'handle',return_value='Hazır') as handle:
                selection=brain_core_map.file_selection('group_sum',[str(a)],options)
                self.assertEqual(brain_core_map.validate_file_selection(selection),selection)
                self.assertEqual(main_documents.execute_file_selection(self.runtime(),selection),'Hazır')
                handle.assert_called_once_with('hamdi',[str(a)],'Sütunlara göre grupla ve topla','.docx',typed_operation='group_sum',typed_parameters={'by':['A'],'sum':['B']})
                with self.assertRaises(ValueError):brain_core_map.file_selection('group_sum',[str(a)])
                with self.assertRaises(ValueError):brain_core_map.file_selection('table',[str(a)],{'format':'.exe'})

    def test_typed_document_output_is_core_validated_and_saved_by_the_specialist(self):
        from modules import main_documents,nxapi,requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.txt';a.write_text('kaynak',encoding='utf8')
            session=SimpleNamespace(last_doc=None)
            runtime=SimpleNamespace(
                _IMG_EXT=(), profile=SimpleNamespace(slug='hamdi'),
                docs=SimpleNamespace(summarize=lambda path:'ÖZET'),
                _session=lambda:session, kb=SimpleNamespace(remember=lambda *a:None),
                output=SimpleNamespace(save_text_result=lambda *a,**k:'C:/out.pdf'))
            with patch.object(nxapi,'allowed',return_value=a),patch.object(requests_state,'check'):
                selected=brain_core_map.file_selection('ozet',[str(a)],{'format':'pdf'})
                self.assertEqual(selected['options'],{'format':'pdf'})
                self.assertIn('kaydettim: C:/out.pdf',main_documents.execute_file_selection(runtime,selected))
                self.assertEqual(session.last_doc,('ÖZET',str(a),'ozet'))
                for bad in ({'format':'.pdf'},{'format':'exe'},{'format':'pdf','extra':1}):
                    with self.subTest(bad=bad),self.assertRaises(ValueError):
                        brain_core_map.file_selection('ozet',[str(a)],bad)
                with self.assertRaises(ValueError):
                    brain_core_map.file_selection('ozet',[str(a),str(a)],{'format':'pdf'})

    def test_table_instruction_preserved_in_selection_history_and_worker(self):
        from modules import main_documents,nxapi,requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.pdf';b=Path(folder)/'b.docx'
            for path in (a,b):path.write_bytes(b'x')
            paths=[str(a),str(b)]
            options={'format':'.xlsx','instruction':'Sütunlar: Tarih, Tutar'}
            with patch.object(nxapi,'allowed',side_effect=lambda p:Path(p)),patch.object(requests_state,'check'),patch.object(workbench,'handle',return_value='Hazır') as handle:
                selected=brain_core_map.file_selection('table',paths,options)
                self.assertEqual(brain_core_map.validate_file_selection(selected),selected)
                self.assertIn(options['instruction'],main_documents.file_selection_label(selected))
                self.assertEqual(main_documents.execute_file_selection(self.runtime(),selected),'Hazır')
                handle.assert_called_once_with('hamdi',paths,'Önemli yerleri tablo yap: Sütunlar: Tarih, Tutar','.xlsx',typed_operation=None,typed_parameters=None)
                for bad in ('','  ','x'*4001,'a\x00b',123):
                    with self.subTest(bad=bad),self.assertRaises(ValueError):
                        brain_core_map.file_selection('table',paths,{'format':'.xlsx','instruction':bad})
                with self.assertRaises(ValueError):
                    brain_core_map.file_selection('compare',paths,options)
                self.assertEqual(handle.call_count,1)

    def test_explicit_dedupe_columns_survive_queue_validation(self):
        from modules import main_documents,nxapi,requests_state
        with tempfile.TemporaryDirectory() as folder:
            a=Path(folder)/'a.csv';a.write_text('A,B',encoding='utf8')
            options={'format':'.xlsx','columns':['A']}
            with patch.object(nxapi,'allowed',return_value=a),patch.object(requests_state,'check'),patch.object(workbench,'handle',return_value='Hazır') as handle:
                selected=brain_core_map.file_selection('dedupe',[str(a)],options)
                self.assertEqual(brain_core_map.validate_file_selection(selected),selected)
                self.assertIn(': A',main_documents.file_selection_label(selected))
                self.assertEqual(main_documents.execute_file_selection(self.runtime(),selected),'Hazır')
                handle.assert_called_once_with('hamdi',[str(a)],'Tekrar eden satırları temizle','.xlsx',typed_operation='dedupe',typed_parameters={'columns':['A']})
                for columns in ([],['A','a'],[''],123):
                    with self.assertRaises(ValueError):
                        brain_core_map.file_selection('dedupe',[str(a)],{'format':'.xlsx','columns':columns})

    def test_multi_summary_preserves_sources_and_does_not_pin_last_document(self):
        from modules import main_documents,nxapi,requests_state
        from unittest.mock import Mock
        runtime=self.runtime()
        session=SimpleNamespace(last_doc=('old','old.txt','ozet'))
        runtime._session=lambda:session
        runtime.docs=SimpleNamespace(summarize=Mock(side_effect=['Birinci özet',ValueError('Okunamadı'),'Üçüncü özet']))
        runtime.kb=SimpleNamespace(remember=Mock())
        with tempfile.TemporaryDirectory() as folder:
            files=[Path(folder)/name for name in ('a.txt','b.pdf','c.docx')]
            for p in files:p.write_bytes(b'data')
            paths=list(map(str,files))
            with patch.object(nxapi,'allowed',side_effect=lambda p:Path(p)),patch.object(requests_state,'check'):
                selected=brain_core_map.file_selection('ozet',paths)
                self.assertEqual(brain_core_map.validate_file_selection(selected),selected)
                result=main_documents.execute_file_selection(runtime,selected)
                self.assertIn('2/3 belge özetlendi',result)
                self.assertIn('**a.txt**\nBirinci özet',result)
                self.assertIn('**b.pdf**\nÖzetlenemedi: Okunamadı',result)
                self.assertIn('**c.docx**\nÜçüncü özet',result)
                self.assertEqual([c.args[0] for c in runtime.docs.summarize.call_args_list],paths)
                self.assertEqual([c.args[1] for c in runtime.kb.remember.call_args_list],[paths[0],paths[2]])
                self.assertIsNone(session.last_doc)
                with self.assertRaises(ValueError):brain_core_map.file_selection('ozet',[paths[0],paths[0]])
                image=Path(folder)/'a.png';image.write_bytes(b'x')
                with self.assertRaises(ValueError):brain_core_map.file_selection('ozet',[paths[0],str(image)])
                with self.assertRaises(ValueError):brain_core_map.file_selection('ozet',paths,{'format':'.xlsx'})

    def test_multi_summary_cancellation_does_not_read_next_source(self):
        from modules import main_documents,nxapi,requests_state
        from unittest.mock import Mock
        runtime=self.runtime()
        runtime._session=lambda:SimpleNamespace(last_doc=None)
        runtime.docs=SimpleNamespace(summarize=Mock(return_value='özet'))
        runtime.kb=SimpleNamespace(remember=Mock())
        with tempfile.TemporaryDirectory() as folder:
            paths=[str(Path(folder)/name) for name in ('a.txt','b.txt')]
            for p in paths:Path(p).write_text('text',encoding='utf8')
            with patch.object(nxapi,'allowed',side_effect=lambda p:Path(p)),patch.object(requests_state,'check',side_effect=[None,requests_state.Cancelled('dur')]):
                selected=brain_core_map.file_selection('ozet',paths)
                with self.assertRaises(requests_state.Cancelled):main_documents.execute_file_selection(runtime,selected)
            runtime.docs.summarize.assert_called_once_with(paths[0])
            runtime.kb.remember.assert_not_called()

    def test_watcher_native_selection_reuses_domain_validator_and_executor(self):
        from modules import main_documents,watcher,requests_state
        proposal={'operation':'add','folder':'downloads','extensions':['.pdf'],'action':'summary','instruction':''}
        with patch.object(requests_state,'check'),patch.object(watcher,'apply',return_value='watching') as apply:
            selected=brain_core_map.file_selection('watcher',[],proposal)
            self.assertEqual(main_documents.execute_file_selection(self.runtime(),selected),'watching')
            apply.assert_called_once_with('hamdi',proposal)
            with self.assertRaises(ValueError):brain_core_map.file_selection('watcher',[],{**proposal,'folder':'unknown'})
            with self.assertRaises(ValueError):brain_core_map.file_selection('watcher',['anything'],proposal)

    def test_every_file_panel_label_matches_the_existing_exact_protocol(self):
        from modules import nxapi, main_documents
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'rapor.pdf';p.write_bytes(b'pdf')
            with patch.object(nxapi,'allowed',return_value=p):
                for operation in nxapi.ACTIONS:
                    with self.subTest(operation=operation):
                        self.assertTrue(main_documents.explicit_ui_file_command(
                            nxapi.action_command(str(p),operation),self.runtime()._FILE_CMD))

    def test_disallowed_file_and_followup_without_paths(self):
        from modules import main_documents, nxapi
        with patch.object(nxapi, "allowed", return_value=None):
            self.assertIn("erişemiyorum", main_documents._file_command(self.runtime(), '"C:/gizli/a.pdf" "C:/x/b.pdf" tablo yap'))
        # The raw language-followup adapter was physically retired.
        self.assertFalse(hasattr(workbench, "followup"))
        self.assertIsNone(main_documents._file_command(self.runtime(), "merhaba"))


if __name__ == "__main__":
    unittest.main()
