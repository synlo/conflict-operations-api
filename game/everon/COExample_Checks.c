// Conflict Operations. Run COExample_Checks.Run() in a separate Workbench test addon.
class COExample_Checks
{
    static bool Run()
    {
        if (COExample_Balance.AllowsCounts(10, 6, "", "US")) return false;
        if (!COExample_Balance.AllowsCounts(10, 6, "US", "USSR")) return false;
        if (COExample_Balance.AllowsCounts(64, 64, "", "US")) return false;
        if (COExample_Balance.AllowsCounts(20, 20, "", "FIA")) return false;
        if (!COExample_Balance.AllowsCounts(20, 10, "", "USSR")) return false;

        COAPI_OptionalWorkBudget budget = new COAPI_OptionalWorkBudget();
        for (int timeMs = 0; timeMs <= 5000; timeMs += 1000)
            budget.Observe(timeMs, 50);
        if (budget.Level(5000) != 5) return false;
        for (int healthy = 6000; healthy <= 30000; healthy += 1000)
            budget.Observe(healthy, 120);
        if (budget.Level(30000) != 5) return false;
        for (int more = 31000; more <= 80000; more += 1000)
            budget.Observe(more, 120);
        if (budget.Level(80000) != 0) return false;
        COAPI_OptionalWorkBudget busy = new COAPI_OptionalWorkBudget();
        for (int tick = 0; tick <= 5000; tick += 1000)
            busy.Observe(tick, 35);
        if (busy.Level(5000) != 5 || busy.PatrolLevel(5000) != 7) return false;
        if (busy.PatrolLevel(10001) != 0) return false;
        budget.Observe(90000, 50);
        return budget.Level(90000) == 0;
    }
}
