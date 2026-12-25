-- A call held by Sarvam's voice agent. The pass lets that one call collect Galla's sentences, and nothing else.
ALTER TABLE calls ADD COLUMN agent_pass BYTEA UNIQUE;
ALTER TABLE calls ADD COLUMN agent_heard INT NOT NULL DEFAULT 0;  -- how many turns the agent already has
