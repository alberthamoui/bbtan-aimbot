import csv
import io
import json
import random
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

import vision
from jogo_local.estado import Bloco, Estado, celulas_de
from jogo_local.fisica import angulo_aleatorio_pra_cima
from jogo_local.gerador import Gerador
from jogo_local.jogo import Jogo
from tools import analisar_capturas as ac, estatisticas_fileiras as stats
from tools import calibrate_hp_digits
from tools import capturar_jogo as captura
from tools import validar_desenho_local as validacao


class LocalGameTest(unittest.TestCase):
    def test_new_row_avoids_surviving_large_blocks(self):
        for colunas in ((0,), (0, 2, 4)):
            with self.subTest(colunas=colunas):
                est = Estado(rodada=50, blocos=[Bloco(c, 1, "2x2") for c in colunas])
                Gerador(random.Random(0)).nova_fileira(est)

                celulas = [c for b in est.blocos for c in celulas_de(b)]
                celulas += [(p.coluna, p.fileira) for p in est.powerups]
                self.assertEqual(len(celulas), len(set(celulas)))
                self.assertEqual(sum(p.tipo == "+" for p in est.powerups), 1)

    def test_gameplay_randomness_does_not_change_seeded_rows(self):
        a, b = Jogo(seed=0), Jogo(seed=0)
        self.assertEqual(a.est, b.est)
        b.disparar(90)
        angulo_aleatorio_pra_cima(b.rodada.rng)
        a.novo_jogo()
        b.novo_jogo()
        self.assertEqual(a.est, b.est)

    def test_occupied_cells_do_not_change_subsequent_seeded_rows(self):
        livre, ocupado = (Gerador(random.Random(0)) for _ in range(2))
        livre.nova_fileira(Estado(rodada=50))
        ocupado.nova_fileira(Estado(rodada=50, blocos=[Bloco(c, 1, "2x2") for c in (0, 2, 4)]))

        for rodada in range(51, 71):
            a, b = Estado(rodada=rodada), Estado(rodada=rodada)
            livre.nova_fileira(a)
            ocupado.nova_fileira(b)
            self.assertEqual(a, b, f"rodada {rodada}")


class RowStatisticsTest(unittest.TestCase):
    def test_game_over_capture_is_not_counted_as_a_round(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            ref = pasta / "referencia"
            ref.mkdir()
            regiao = dict(left=0, top=0, width=452, height=578)
            jogavel, fim = ref / "tela_t001.png", ref / "tela_t002.png"
            (ref / "regioes.json").write_text(
                json.dumps({"GAME_REGION": regiao, jogavel.name: regiao, fim.name: regiao}),
                encoding="utf-8",
            )
            cv2.imwrite(str(jogavel), np.zeros((578, 452, 3), dtype=np.uint8))
            cv2.imwrite(str(fim), np.full((578, 452, 3), 255, dtype=np.uint8))
            with patch.object(ac, "ler_rodada", side_effect=[1, -1]) as ocr:
                linhas = ac.analisar_pasta(pasta)
            self.assertEqual([l["rodada"] for l in linhas], [1])
            ocr.assert_called_once()

            jogavel.unlink()
            self.assertEqual(ac.analisar_pasta(pasta), [])
            self.assertEqual((pasta / "analise_rodadas.csv").read_text(), "")

    def test_short_session_does_not_overwrite_statistics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            captura = root / "logs" / "captura_analise_1"
            captura.mkdir(parents=True)
            with (captura / "analise_rodadas.csv").open("w", newline="") as arq:
                csv.writer(arq).writerows([["rodada", "novos", "pu_novos"], [1, "[]", "[]"]])
            saida = root / "fileiras.json"
            saida.write_text("dados anteriores", encoding="utf-8")
            with patch.multiple(stats, RAIZ=root, SAIDA=saida):
                with self.assertRaisesRegex(SystemExit, "fileiras.json preservado"):
                    stats.main()
            self.assertEqual(saida.read_text(encoding="utf-8"), "dados anteriores")


class CaptureAlignmentTest(unittest.TestCase):
    def test_board_only_capture_is_aligned_to_reference_margins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tela_t001.png"
            w, h = validacao.GW, validacao.GH
            x, y = validacao.BX, validacao.BY
            frame = np.zeros((h, w, 3), dtype=np.uint8)
            frame[0, 0], frame[-1, -1] = (10, 20, 30), (40, 50, 60)
            cv2.imwrite(str(path), frame)
            regiao = dict(left=1, top=2, width=w, height=h)
            path.with_name("regioes.json").write_text(
                json.dumps({"GAME_REGION": regiao, path.name: regiao}), encoding="utf-8"
            )
            img = validacao.ler_captura(path)
            np.testing.assert_array_equal(img[y : y + h, x : x + w], frame)

    def test_manual_capture_reports_windows_requirement_before_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "capturas"
            erro = io.StringIO()
            with (patch.object(captura, "PASTA_BASE", destino),
                  patch.object(captura.sys, "argv", ["capturar_jogo.py"]),
                  patch.object(captura.sys, "platform", "linux"),
                  redirect_stderr(erro), self.assertRaises(SystemExit) as saida):
                captura.main()
            self.assertEqual(saida.exception.code, 2)
            self.assertIn("requer Windows", erro.getvalue())
            self.assertFalse(destino.exists())


class HpDigitCalibrationTest(unittest.TestCase):
    def test_calibration_uses_hp_digits_folder_and_height(self):
        self.assertEqual(calibrate_hp_digits.TEMPLATES_DIR, vision._HP_DIGITS_DIR)
        self.assertEqual(calibrate_hp_digits.TEMPLATES_DIR.name, "hp_digits")
        self.assertEqual(calibrate_hp_digits.DIGIT_H, vision._HP_DIGIT_H)

    def test_saved_template_is_loaded_and_matched_by_hp_ocr(self):
        crop = np.zeros((20, 12), dtype=np.uint8)
        crop[1:4, 1:11] = 255
        crop[4:19, 8:11] = 255

        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp) / "hp_digits"
            templates = {}
            with (
                patch.object(vision, "_HP_DIGITS_DIR", pasta),
                patch.object(calibrate_hp_digits, "TEMPLATES_DIR", pasta),
                patch.object(vision, "_HP_DIGIT_TEMPLATES", templates),
                patch.object(calibrate_hp_digits, "_HP_DIGIT_TEMPLATES", templates),
            ):
                path, _ = calibrate_hp_digits.save_template("7", crop)
                self.assertEqual(path, pasta / "7.png")
                saved_img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
                self.assertIsNotNone(saved_img)
                self.assertEqual(saved_img.shape[0], vision._HP_DIGIT_H)
                self.assertEqual(calibrate_hp_digits.suggest_digit(crop), "7")

                cv2.imwrite(str(pasta / "7_123456.png"), saved_img)
                self.assertEqual(calibrate_hp_digits.load_saved_state(), {"7": True})

                templates.clear()
                vision._load_hp_digit_templates()
                self.assertEqual(vision._match_hp_digit(crop), "7")

                self.assertTrue(calibrate_hp_digits.delete_template("7"))
                self.assertFalse(path.exists())
                self.assertIsNone(calibrate_hp_digits.suggest_digit(crop))

    def test_triangle_extraction_matches_hp_reader_padding_and_mask(self):
        frame = np.zeros((80, 80, 3), dtype=np.uint8)
        frame[10:64, 10:64] = (80, 180, 240)
        # Draw a dark stroke starting at x=14 (inside pad=2, clipped by pad=w//6=9)
        frame[20:40, 14:22] = (10, 10, 10)
        tri = vision.Block(
            x=10,
            y=10,
            w=54,
            h=54,
            cx=37.0,
            cy=37.0,
            block_type=vision.BlockType.TRIANGLE,
            row_index=5,
            col_index=1,
        )
        with (
            patch.object(calibrate_hp_digits, "detect_blocks", return_value=[tri]),
            patch.object(
                calibrate_hp_digits,
                "_get_block_text_mask",
                wraps=vision._get_block_text_mask,
            ) as mask_spy,
        ):
            _, comps = calibrate_hp_digits.extract_components_from_blocks(frame)

        mask_spy.assert_called_once()
        self.assertTrue(mask_spy.call_args.kwargs.get("is_triangle"))
        self.assertEqual(len(comps), 1)
        self.assertEqual(comps[0]["roi_origin"], (2, 2))
        self.assertEqual(comps[0]["comp_bbox"][2], 8)
