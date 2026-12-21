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
        for (int timeMs = 0; timeMs <= 15000; timeMs += 1000)
            budget.Observe(timeMs, 50);
        if (budget.Level(15000) != 5) return false;
        if (budget.Level(20001) != 0) return false;
        budget.Observe(21000, 120);
        return budget.Level(21000) == 0;
    }
}
