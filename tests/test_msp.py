from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gerador_msp.app import order_offer_combinations, propagated_row_values
from gerador_msp.core import GradeOption, ModelError, Offer, School, Session, file_sha256, inspect_model


SOURCE = Path(r"C:\Users\Nicolas Ayres\Downloads\MA2027-Centro_Educacional_Desafio (3).xlsx")


def school(name="Escola A", codent=12345, grades=("1° ano", "2° ano"), shifts=("Manhã", "Tarde"), metadata="email:nicolas.ayres@redealumni.com"):
    offers = tuple(
        Offer(
            step="Ensino Fundamental I" if grade.startswith(("1", "2", "3", "4", "5")) else "Ensino Fundamental II",
            grade=grade,
            shift=shift,
            monthly_fee=1000 + index,
            discount_percentage=50 - index,
            registration_fee=500 + index,
            total_seats=10 + index,
        )
        for index, (grade, shift) in enumerate((g, s) for g in grades for s in shifts)
    )
    return School(
        name=name,
        codent=codent,
        year=2027,
        offer_type="Normal",
        partnership_type=111,
        metadata=metadata,
        offers=offers,
        additional_information="Teste automatizado",
    )


class MSPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.model_path = self.root / "model.xlsx"
        shutil.copy2(SOURCE, self.model_path)

    def tearDown(self):
        self.temp.cleanup()

    def test_01_valid_model_and_metadata(self):
        info = inspect_model(self.model_path)
        self.assertIn("email:nicolas.ayres@redealumni.com", info.metadata_options)
        self.assertIn("1° ano", info.grades)
        self.assertIn(("Ensino Médio", "1° ano"), [(o.step, o.grade) for o in info.grade_options])

    def test_02_model_without_metadata_is_blocked(self):
        wb = load_workbook(self.model_path)
        ws = wb["Modelo Sem Parar"]
        for row in range(2, ws.max_row + 1):
            ws.cell(row, 17).value = None
        padrao = wb["Padrao"]
        for row in range(2, padrao.max_row + 1):
            padrao.cell(row, 6).value = None
        wb.save(self.model_path)
        wb.close()
        with self.assertRaisesRegex(ModelError, "Não foi encontrado Metadata"):
            inspect_model(self.model_path)

    def test_03_two_schools_share_one_workbook_without_mixing(self):
        session = Session(inspect_model(self.model_path))
        session.add_school(school("Escola A", 11111))
        session.add_school(school("Escola B", 22222, grades=("6° ano",), shifts=("Integral",)))
        output = session.generate(self.root / "out")
        wb = load_workbook(output, data_only=False)
        ws = wb["Modelo Sem Parar"]
        rows = [[ws.cell(r, c).value for c in range(2, 18)] for r in range(2, 7)]
        wb.close()
        self.assertEqual([r[0] for r in rows], ["Escola A"] * 4 + ["Escola B"])
        self.assertEqual([r[1] for r in rows], [11111] * 4 + [22222])

    def test_04_five_schools(self):
        session = Session(inspect_model(self.model_path))
        for i in range(5):
            session.add_school(school(f"Escola {i + 1}", 10000 + i, grades=("1° ano",), shifts=("Manhã",)))
        output = session.generate(self.root / "out")
        wb = load_workbook(output)
        ws = wb["Modelo Sem Parar"]
        self.assertEqual([ws.cell(r, 2).value for r in range(2, 7)], [f"Escola {i}" for i in range(1, 6)])
        wb.close()

    def test_05_metadata_replicated_to_every_offer(self):
        session = Session(inspect_model(self.model_path))
        session.add_school(school())
        session.add_school(school("Escola B", 22222, grades=("6° ano",), shifts=("Integral",)))
        output = session.generate(self.root / "out")
        wb = load_workbook(output)
        ws = wb["Modelo Sem Parar"]
        self.assertEqual({ws.cell(r, 17).value for r in range(2, 7)}, {"email:nicolas.ayres@redealumni.com"})
        wb.close()

    def test_06_removed_school_is_not_generated(self):
        session = Session(inspect_model(self.model_path))
        session.add_school(school("Remover", 11111))
        session.add_school(school("Manter", 22222, grades=("1° ano",), shifts=("Manhã",)))
        session.remove_school(0)
        output = session.generate(self.root / "out")
        wb = load_workbook(output)
        ws = wb["Modelo Sem Parar"]
        self.assertEqual(ws["B2"].value, "Manter")
        self.assertNotIn("Remover", [ws.cell(r, 2).value for r in range(2, 20)])
        wb.close()

    def test_07_output_folder_is_created(self):
        output_dir = self.root / "Desktop" / "MSPoutput"
        session = Session(inspect_model(self.model_path), [school(grades=("1° ano",), shifts=("Manhã",))])
        output = session.generate(output_dir)
        self.assertTrue(output_dir.is_dir())
        self.assertTrue(output.is_file())

    def test_08_existing_folder_is_reused_without_overwrite(self):
        output_dir = self.root / "MSPoutput"
        output_dir.mkdir()
        session = Session(inspect_model(self.model_path), [school(grades=("1° ano",), shifts=("Manhã",))])
        moment = datetime(2026, 8, 7, 16, 39, 0)
        first = session.generate(output_dir, now=moment)
        second = session.generate(output_dir, now=moment)
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists() and second.exists())

    def test_09_original_model_is_unchanged(self):
        before = file_sha256(self.model_path)
        session = Session(inspect_model(self.model_path), [school()])
        session.generate(self.root / "out")
        self.assertEqual(before, file_sha256(self.model_path))

    def test_multiple_metadata_can_be_selected_per_school(self):
        wb = load_workbook(self.model_path)
        ws = wb["Modelo Sem Parar"]
        ws["Q3"] = "email:outra.pessoa@empresa.com"
        wb.save(self.model_path)
        wb.close()
        info = inspect_model(self.model_path)
        self.assertIn("email:outra.pessoa@empresa.com", info.metadata_options)
        session = Session(info)
        session.add_school(school("A", 11111, grades=("1° ano",), shifts=("Manhã",)))
        session.add_school(school("B", 22222, grades=("2° ano",), shifts=("Tarde",), metadata="email:outra.pessoa@empresa.com"))
        output = session.generate(self.root / "out")
        result = load_workbook(output)
        result_ws = result["Modelo Sem Parar"]
        self.assertEqual(result_ws["Q2"].value, "email:nicolas.ayres@redealumni.com")
        self.assertEqual(result_ws["Q3"].value, "email:outra.pessoa@empresa.com")
        result.close()

    def test_offer_values_can_differ_by_grade_and_shift(self):
        session = Session(inspect_model(self.model_path))
        custom = School(
            "Valores diferentes", 33333, 2027, "Normal", 111,
            "email:nicolas.ayres@redealumni.com",
            (
                Offer("Ensino Fundamental I", "1° ano", "Manhã", 900, 40, 300, 5),
                Offer("Ensino Fundamental I", "1° ano", "Tarde", 950, 45, 350, 8),
                Offer("Ensino Médio", "2° ano", "Noturno", 1200, 30, 500, 12),
            ),
        )
        session.add_school(custom)
        output = session.generate(self.root / "out")
        wb = load_workbook(output)
        ws = wb["Modelo Sem Parar"]
        self.assertEqual([ws.cell(2, c).value for c in (5, 6, 7, 8, 10, 11, 12)], ["Ensino Fundamental I", "1° ano", "Manhã", 900, 40, 300, 5])
        self.assertEqual([ws.cell(3, c).value for c in (5, 6, 7, 8, 10, 11, 12)], ["Ensino Fundamental I", "1° ano", "Tarde", 950, 45, 350, 8])
        self.assertEqual([ws.cell(4, c).value for c in (5, 6, 7, 8, 10, 11, 12)], ["Ensino Médio", "2° ano", "Noturno", 1200, 30, 500, 12])
        wb.close()

    def test_offer_combinations_are_grouped_by_stage_and_shift(self):
        options = (
            GradeOption("Educação Infantil", "Berçário"),
            GradeOption("Educação Infantil", "G1"),
            GradeOption("Ensino Fundamental I", "1° ano"),
        )
        combinations = order_offer_combinations(options, ("Manhã", "Tarde"))
        self.assertEqual(
            [(option.step, option.grade, shift) for option, shift in combinations],
            [
                ("Educação Infantil", "Berçário", "Manhã"),
                ("Educação Infantil", "G1", "Manhã"),
                ("Educação Infantil", "Berçário", "Tarde"),
                ("Educação Infantil", "G1", "Tarde"),
                ("Ensino Fundamental I", "1° ano", "Manhã"),
                ("Ensino Fundamental I", "1° ano", "Tarde"),
            ],
        )

    def test_offer_combinations_accept_different_shifts_for_each_stage(self):
        options = (
            GradeOption("Educação Infantil", "Berçário"),
            GradeOption("Educação Infantil", "G1"),
            GradeOption("Ensino Fundamental I", "1° ano"),
            GradeOption("Ensino Fundamental II", "6° ano"),
            GradeOption("Ensino Médio", "1° ano"),
        )
        stage_shifts = {
            "Educação Infantil": ("Manhã", "Tarde", "Integral"),
            "Ensino Fundamental I": ("Tarde",),
            "Ensino Fundamental II": ("Manhã", "Tarde"),
            "Ensino Médio": ("Manhã",),
        }

        combinations = order_offer_combinations(options, stage_shifts)

        self.assertEqual(len(combinations), 10)
        self.assertEqual(
            [(option.step, option.grade, shift) for option, shift in combinations],
            [
                ("Educação Infantil", "Berçário", "Manhã"),
                ("Educação Infantil", "G1", "Manhã"),
                ("Educação Infantil", "Berçário", "Tarde"),
                ("Educação Infantil", "G1", "Tarde"),
                ("Educação Infantil", "Berçário", "Integral"),
                ("Educação Infantil", "G1", "Integral"),
                ("Ensino Fundamental I", "1° ano", "Tarde"),
                ("Ensino Fundamental II", "6° ano", "Manhã"),
                ("Ensino Fundamental II", "6° ano", "Tarde"),
                ("Ensino Médio", "1° ano", "Manhã"),
            ],
        )
    def test_apply_first_row_by_stage_and_shift(self):
        infant = GradeOption("Educação Infantil", "Berçário")
        infant_g1 = GradeOption("Educação Infantil", "G1")
        fund = GradeOption("Ensino Fundamental I", "1° ano")
        rows = [
            (infant, "Manhã", ("2000", "40", "300", "10")),
            (infant_g1, "Manhã", ("", "", "", "")),
            (infant, "Tarde", ("1400", "35", "250", "8")),
            (infant_g1, "Tarde", ("", "", "", "")),
            (fund, "Manhã", ("1800", "30", "400", "12")),
        ]
        self.assertEqual(
            propagated_row_values(rows, by_stage_shift=True),
            [
                ("2000", "40", "300", "10"),
                ("2000", "40", "300", "10"),
                ("1400", "35", "250", "8"),
                ("1400", "35", "250", "8"),
                ("1800", "30", "400", "12"),
            ],
        )
        self.assertEqual(propagated_row_values(rows, by_stage_shift=False)[-1], rows[0][2])


if __name__ == "__main__":
    unittest.main(verbosity=2)
