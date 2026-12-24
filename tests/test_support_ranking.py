import unittest

from coapi.framework.support_ranking import Entry, leaderboard


class RankingTests(unittest.TestCase):
    def test_tied_gifts_and_cent_difference(self):
        people = {"a":"Zulu", "b":"Alpha", "c":"Bravo"}
        amounts = {"a":("Zulu", 2002, 1), "b":("Alpha", 2001, 2), "c":("Bravo", 2001, 3)}
        self.assertEqual(leaderboard(people, amounts), [
            Entry(1, "Zulu", 2002, 1), Entry(2, "Alpha", 2001, 2), Entry(3, "Bravo", 2001, 3)])

    def test_no_rank_for_name_or_stale_consent(self):
        people = {"a":"New", "b":"Bravo", "c":"Alpha"}
        amounts = {"a":("Old", 9500, 4), "b":("Bravo", 100, 2), "d":("Absent", 4000, 3)}
        ranked = [Entry(1, "Bravo", 100, 2)]
        self.assertEqual(leaderboard(people, amounts, include_names=False), ranked)
        self.assertEqual(leaderboard(people, amounts), ranked + [
            Entry(None, "Alpha", 0, 0), Entry(None, "New", 0, 0)])

    def test_counts_bound_to_account_and_rank_survives_paging(self):
        people = {str(i):"Pilot" for i in range(20)}
        amounts = {key:(alias,1000,int(key)+1) for key,alias in people.items()}
        result = leaderboard(people, amounts)
        self.assertEqual(result[16].rank, 17)
        self.assertEqual([r.gifts for r in result], [int(x)+1 for x in sorted(people)])
        self.assertEqual(leaderboard({}, amounts), [])
