-- How many minutes of a live call are already counted in the day's spending.
ALTER TABLE calls ADD COLUMN agent_minutes INT NOT NULL DEFAULT 1;
