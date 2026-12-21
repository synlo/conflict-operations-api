// Conflict Operations, Everon 2.5.26. Standalone count rules, extracted and renamed 2026-12-20.
// The server must supply the actual team counts and current membership.
class COExample_Balance
{
	static const int TEAM_CAP = 64;
	static const int MAX_GAP = 4;

	static bool IsTeam(string key)
	{
		return key == "US" || key == "USSR";
	}

	static bool AllowsCounts(int us, int ussr, string current, string requested)
	{
		if (!IsTeam(requested)) return false;
		if (current == requested) return true;
		if (us < 0 || ussr < 0) return false;
		// A switch changes the difference by two. A departing squad can leave
		// a gap above the limit, so always admit a move that reduces that gap.
		int before = us - ussr;
		if (requested == "US" && us >= TEAM_CAP) return false;
		if (requested == "USSR" && ussr >= TEAM_CAP) return false;
		if (current == "US") us--;
		if (current == "USSR") ussr--;
		if (requested == "US") us++;
		else ussr++;
		int gap = us - ussr;
		if (gap < 0) gap = -gap;
		if (before < 0) before = -before;
		return gap <= MAX_GAP || gap < before;
	}
}
