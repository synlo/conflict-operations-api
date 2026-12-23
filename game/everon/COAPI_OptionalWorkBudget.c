// Conflict Operations 2.5.30 candidate. Server timing only.
class COAPI_OptionalWorkBudget
{
	protected int m_Last = -1, m_Level, m_Worse = -1, m_Better = -1;
	protected int m_Pending;
	protected float m_FrameMs;
	// Patrol-only pressure can deepen independently of the legacy 0..5 budget.
	protected int m_Below50 = -1, m_Below40 = -1, m_EaseSince = -1, m_Extra;

	int PatrolLevel(int now)
	{
		int stage = Level(now);
		if (stage < 5) return stage;
		return stage + m_Extra;
	}

	protected void ObservePatrol(int now)
	{
		if (m_FrameMs > 20.0)
		{
			if (m_Below50 < 0) m_Below50 = now;
		}
		else m_Below50 = -1;
		if (m_FrameMs > 25.0)
		{
			if (m_Below40 < 0) m_Below40 = now;
		}
		else m_Below40 = -1;

		if (m_Below40 >= 0 && now - m_Below40 >= 5000) m_Extra = 2;
		else if (m_Below50 >= 0 && now - m_Below50 >= 5000 && m_Extra == 0) m_Extra = 1;

		if (m_Extra == 0 || (m_Extra == 2 && m_Below40 >= 0) || (m_Extra == 1 && m_Below50 >= 0))
		{
			m_EaseSince = -1;
			return;
		}
		if (m_EaseSince < 0) m_EaseSince = now;
		if (now - m_EaseSince >= 30000)
		{
			m_Extra--;
			m_EaseSince = now;
		}
	}

	int Level(int now)
	{
		if (m_Last < 0 || now < m_Last || now - m_Last > 5000) return 0;
		return m_Level;
	}

	void Observe(int now, float fps)
	{
		if (!(fps > 0 && fps <= 1000)) return;
		if (m_Last < 0 || now <= m_Last || now - m_Last > 5000)
		{
			m_Worse = -1;
			m_Better = -1;
			m_Level = 0;
			m_Below50 = -1; m_Below40 = -1; m_EaseSince = -1; m_Extra = 0;
			m_FrameMs = 1000.0 / fps;
		}
		m_Last = now;
		m_FrameMs += 0.2 * (1000.0 / fps - m_FrameMs);
		ObservePatrol(now);
		int target;
		if (m_FrameMs > 1000.0 / 60) target = 5;
		else if (m_FrameMs > 1000.0 / 75) target = 4;
		else if (m_FrameMs > 1000.0 / 90) target = 3;
		else if (m_FrameMs > 1000.0 / 100) target = 2;
		else if (m_FrameMs > 1000.0 / 110) target = 1;

		if (target > m_Level)
		{
			m_Better = -1;
			if (m_Worse < 0) { m_Worse = now; m_Pending = target; }
			m_Pending = Math.Min(m_Pending, target);
			if (now - m_Worse >= 5000) { m_Level = m_Pending; m_Worse = -1; }
		}
		else if (target < m_Level)
		{
			m_Worse = -1;
			if (m_Better < 0) { m_Better = now; m_Pending = target; }
			m_Pending = Math.Max(m_Pending, target);
			if (now - m_Better >= 30000) { m_Level = m_Pending; m_Better = -1; }
		}
		else { m_Worse = -1; m_Better = -1; }
	}
}
