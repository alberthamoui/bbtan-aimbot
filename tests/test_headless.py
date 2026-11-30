import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest


class HeadlessSmokeTest(unittest.TestCase):
    def test_one_local_turn_without_desktop(self):
        env = os.environ.copy()
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        with tempfile.TemporaryDirectory() as workdir:
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from pathlib import Path; import log_turno, main, sys; "
                    "log_turno.PASTA = Path('logs'); main.main(); "
                    "assert 'pyautogui' not in sys.modules",
                    "--rapido", "--sem-janelas", "--seed", "7", "--max-turns", "1",
                ],
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("disparo executado", output)
        self.assertIn("Total de turnos jogados: 1", output)

    def test_local_turn_with_double_calibration(self):
        env = os.environ.copy()
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        script = textwrap.dedent("""
            from pathlib import Path
            import re
            import config as cfg

            gx, gy = cfg.GAME_REGION[:2]
            region = (gx, gy, 2 * cfg.REF_LARGURA, 2 * 578)
            path = Path(cfg.__file__)
            source = re.sub(r"^GAME_REGION = .*", f"GAME_REGION = {region!r}",
                            path.read_text(encoding="utf-8"), count=1, flags=re.MULTILINE)
            exec(compile(source, path, "exec"), vars(cfg))
            assert cfg.ESCALA == 2

            import log_turno
            import main
            import tela
            import vision
            from jogo_local.backend import BackendLocal
            from jogo_local import geometria as geo
            from jogo_local.jogo import Jogo

            jogo = Jogo(seed=7)
            backend = BackendLocal(jogo.tela())
            tela.usar(backend)
            assert backend.imagem().shape == (1872, 1144, 3)
            bola = vision.detect_ball(vision.capture_screen())
            assert bola is not None and abs(bola[1] - geo.BOLA_Y) < 2, bola
            assert not vision.detect_retrieve_button()
            jogo.disparar(90)
            backend.atualizar(jogo.tela())
            assert vision.detect_retrieve_button()

            log_turno.PASTA = Path("logs")
            main.main()
        """)
        with tempfile.TemporaryDirectory() as workdir:
            result = subprocess.run(
                [
                    sys.executable, "-c", script,
                    "--rapido", "--sem-janelas", "--seed", "7", "--max-turns", "1",
                ],
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("disparo executado", output)
        self.assertIn("Total de turnos jogados: 1", output)
