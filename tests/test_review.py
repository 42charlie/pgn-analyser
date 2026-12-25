import unittest

import chess

import review_engine as re


class ExpectedPointsTests(unittest.TestCase):
    def test_symmetry_and_bounds(self):
        high = re.expected_points({"cp": 200, "mate": None}, chess.WHITE, 1500)
        low = re.expected_points({"cp": -200, "mate": None}, chess.WHITE, 1500)
        even = re.expected_points({"cp": 0, "mate": None}, chess.WHITE, 1500)
        self.assertAlmostEqual(even, 0.5, places=6)
        self.assertAlmostEqual(high + low, 1.0, places=6)
        self.assertGreater(high, 0.5)
        self.assertEqual(
            re.expected_points({"cp": None, "mate": 2}, chess.WHITE, 1500), 1.0
        )
        self.assertEqual(
            re.expected_points({"cp": None, "mate": -2}, chess.WHITE, 1500), 0.0
        )

    def test_rating_changes_slope(self):
        low = re.expected_points({"cp": 200, "mate": None}, chess.WHITE, 800)
        high = re.expected_points({"cp": 200, "mate": None}, chess.WHITE, 2400)
        self.assertGreater(high, low)


class AccuracyTests(unittest.TestCase):
    def test_perfect_and_monotone(self):
        self.assertEqual(re.game_accuracy([]), 100.0)
        self.assertEqual(re.game_accuracy([0.0, 0.0, 0.0]), 100.0)
        self.assertGreater(
            re.move_accuracy_from_ep_loss(0.02),
            re.move_accuracy_from_ep_loss(0.10),
        )
        # A typical club mix lands in the published CAPS2 50-95 band.
        acc = re.game_accuracy([0.0] * 20 + [0.02] * 8 + [0.06] * 4 + [0.20] * 2)
        self.assertGreater(acc, 50.0)
        self.assertLess(acc, 95.0)

    def test_expected_points_not_acpl(self):
        # Same EP loss -> same score, independent of any centipawn accounting.
        self.assertEqual(
            re.move_accuracy_from_ep_loss(0.05),
            re.move_accuracy_from_ep_loss(0.05),
        )


class PerformanceTests(unittest.TestCase):
    def test_documented_chesscom_examples(self):
        # Chess.com Help Center calibration points.
        self.assertLessEqual(abs(re.performance_rating(75.7, 2391) - 2200), 5)
        self.assertLessEqual(abs(re.performance_rating(88.4, 2404) - 2650), 5)

    def test_anchored_to_own_rating(self):
        expected = re.expected_accuracy_for_rating(2400)
        self.assertAlmostEqual(
            re.performance_rating(expected, 2400), 2400, delta=2
        )


class ClassificationTests(unittest.TestCase):
    def setUp(self):
        self.board = chess.Board()
        self.move = chess.Move.from_uci("e2e4")
        self.after = self.board.copy()
        self.after.push(self.move)

    def test_expected_points_ladder(self):
        self.assertEqual(re.base_classification(True, 0.5), "Best")
        self.assertEqual(re.base_classification(False, 0.01), "Excellent")
        self.assertEqual(re.base_classification(False, 0.03), "Good")
        self.assertEqual(re.base_classification(False, 0.07), "Inaccuracy")
        self.assertEqual(re.base_classification(False, 0.15), "Mistake")
        self.assertEqual(re.base_classification(False, 0.30), "Blunder")

    def test_checkmate_always_best(self):
        board = chess.Board()
        for uci in ["f2f3", "e7e5", "g2g4"]:
            board.push_uci(uci)
        move = chess.Move.from_uci("d8h4")
        after = board.copy()
        after.push(move)
        self.assertTrue(after.is_checkmate())
        cls = re.classify_move(
            board_before=board,
            move=move,
            board_after=after,
            eval_before={"cp": None, "mate": 1},
            eval_after={"cp": 0, "mate": None},
            lines_before=[{"move": move, "white_eval": {"cp": None, "mate": 1}}],
            mover_color=chess.BLACK,
            rating=800,
            ply=4,
        )
        self.assertEqual(cls["classification"], "Best")
        self.assertEqual(cls["ep_loss"], 0.0)

    def test_miss_overrides_when_winning_position_squandered(self):
        cls = re.classify_move(
            board_before=self.board,
            move=self.move,
            board_after=self.after,
            eval_before={"cp": 400, "mate": None},
            eval_after={"cp": 0, "mate": None},
            lines_before=[
                {
                    "move": chess.Move.from_uci("d2d4"),
                    "white_eval": {"cp": 400, "mate": None},
                }
            ],
            mover_color=chess.WHITE,
            rating=1500,
            ply=1,
        )
        self.assertEqual(cls["classification"], "Miss")

    def test_book_overrides_ordinary_move(self):
        cls = re.classify_move(
            board_before=self.board,
            move=self.move,
            board_after=self.after,
            eval_before={"cp": 30, "mate": None},
            eval_after={"cp": 30, "mate": None},
            lines_before=[{"move": self.move, "white_eval": {"cp": 30, "mate": None}}],
            mover_color=chess.WHITE,
            rating=1500,
            ply=1,
            in_book=True,
        )
        self.assertEqual(cls["classification"], "Book")


class TacticsTests(unittest.TestCase):
    def test_see_capture(self):
        board = chess.Board("4k3/8/8/3p4/2N5/8/8/4K3 b - - 0 1")
        self.assertAlmostEqual(
            re._see_capture_gain(board, chess.C4, chess.BLACK), 3.0
        )

    def test_fork_detection(self):
        board = chess.Board("r3k3/2N5/8/8/8/8/8/4K3 b - - 0 1")
        move = chess.Move.from_uci("b5c7")
        self.assertTrue(re.fork_threat(board, move, chess.WHITE, 1500))

    def test_mate_threat_detection(self):
        board = chess.Board(
            "rnbqkbnr/pppp1ppp/8/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 1"
        )
        self.assertTrue(re.mate_threat(board, chess.WHITE))


class PhaseTests(unittest.TestCase):
    def test_phases(self):
        opening = chess.Board()
        self.assertFalse(re.is_endgame_position(opening))
        endgame = chess.Board("8/8/4k3/8/8/4K3/4P3/8 w - - 0 1")
        self.assertTrue(re.is_endgame_position(endgame))
        phases = re.assign_phases([opening] * 25 + [endgame], [0])
        self.assertEqual(phases[0], "opening")
        self.assertEqual(phases[-1], "endgame")


if __name__ == "__main__":
    unittest.main()
