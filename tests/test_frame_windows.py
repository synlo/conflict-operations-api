import unittest
from examples.frame_windows import summarize


class FrameWindows(unittest.TestCase):
    def test_shared_end_different_intervals(self):
        rows = summarize([("A","gm",1,5,100,50,0,65), ("A","gm",2,5,300,0,0,19)])
        self.assertEqual(rows["A","gm",1,0,5]["slow_percent"], 50)
        self.assertEqual(rows["A","gm",2,2,5]["slow_percent"], 0)

    def test_weighted_and_release_scoped(self):
        rows = summarize([("A","spawn",2,10,100,50,1,250), ("A","spawn",2,10,300,0,0,19),
                          ("B","spawn",2,10,100,5,2,105)])
        group = rows["A","spawn",2,5,10]
        self.assertEqual((len(rows), group["reports"], group["slow_percent"], group["hitch_reports"]),
                         (2, 2, 12.5, 1))

    def test_invalid(self):
        for record in [("A","gm",1,2,30,1,1,140), ("A","gm",2,2,20,1,2,140)]:
            with self.assertRaises(ValueError):
                summarize([record])
