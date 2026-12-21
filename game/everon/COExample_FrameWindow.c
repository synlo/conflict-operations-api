// Standalone adaptation of the 2.5.27 spawn and editor samples.
// Create one instance per transition. Pass monotonic deltas in milliseconds.
// On true, read the five public results once. No player or network data.
class COExample_FrameWindow
{
    int throughSeconds, frames, slow, severe, worst;
    protected int m_Elapsed, m_Count, m_Slow, m_Severe, m_Worst;
    protected int m_Next = 2;

    bool Sample(int dt)
    {
        if (!m_Next || dt < 0)
            return false;
        if (dt > 60000)
        {
            m_Next = 0;
            return false;
        }
        m_Elapsed += dt;
        m_Count++;
        if (dt >= 50) m_Slow++;
        if (dt >= 100) m_Severe++;
        m_Worst = Math.Max(m_Worst, dt);
        if (m_Elapsed < m_Next * 1000)
            return false;

        throughSeconds = m_Next;
        frames = m_Count;
        slow = m_Slow;
        severe = m_Severe;
        worst = m_Worst;
        m_Count = 0;
        m_Slow = 0;
        m_Severe = 0;
        m_Worst = 0;
        // Do not manufacture a second observation when a frame spans two boundaries.
        while (m_Next && m_Elapsed >= m_Next * 1000)
        {
            if (m_Next == 60) m_Next = 0;
            else if (m_Next >= 30) m_Next += 15;
            else if (m_Next == 20) m_Next = 30;
            else if (m_Next == 2) m_Next = 5;
            else m_Next += 5;
        }
        return true;
    }

    static bool Check()
    {
        COExample_FrameWindow window = new COExample_FrameWindow();
        for (int i = 0; i < 100; i++)
            window.Sample(20);
        if (window.throughSeconds != 2 || window.frames != 100 || window.slow != 0)
            return false;
        if (!window.Sample(8300) || window.throughSeconds != 5 || window.worst != 8300 || window.severe != 1)
            return false;
        if (window.Sample(10) || !window.Sample(4690) || window.throughSeconds != 15)
            return false;
        return !window.Sample(60001) && !window.Sample(5000);
    }
}
