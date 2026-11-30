import random
import unittest

from jogo_local.estado import Bloco, Estado, celulas_de
from jogo_local.fisica import angulo_aleatorio_pra_cima
from jogo_local.gerador import Gerador
from jogo_local.jogo import Jogo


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
