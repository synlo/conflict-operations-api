// A pure decision function for a server-owned duty lease.
// Supply verified facts from trusted services. Never take these flags from a client.
class COExample_Duty
{
    static bool Allows(bool linked, bool eligible, bool approved, int now, int caseEnd, int policyEnd, int expiry)
    {
        if (!linked || !eligible || !approved)
            return false;
        if (policyEnd <= now || policyEnd - now > 120)
            return false;
        return expiry > now && expiry <= policyEnd && expiry <= caseEnd;
    }

    static bool Check()
    {
        return Allows(true, true, true, 100, 400, 220, 220)
            && !Allows(true, false, true, 100, 400, 220, 220)
            && !Allows(true, true, false, 100, 400, 220, 220)
            && !Allows(true, true, true, 100, 140, 220, 200)
            && !Allows(true, true, true, 100, 400, 220, 100)
            && !Allows(true, true, true, 100, 400, 221, 221);
    }
}
