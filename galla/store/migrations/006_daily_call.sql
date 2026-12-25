-- "Roz call karo". Off until the shopkeeper turns it on.
ALTER TABLE shops ADD COLUMN call_mode TEXT NOT NULL DEFAULT 'off' CHECK (call_mode IN ('off', 'on', 'paused'));
ALTER TABLE shops ADD COLUMN call_days SMALLINT[] NOT NULL DEFAULT '{0,1,2,3,4,5,6}'
  CHECK (cardinality(call_days) > 0 AND call_days <@ '{0,1,2,3,4,5,6}'::smallint[]);
ALTER TABLE shops ADD COLUMN call_set_at TIMESTAMPTZ NOT NULL DEFAULT now();
-- A ring nobody picked up is kept as a call with answered = false.
ALTER TABLE calls ADD COLUMN answered BOOLEAN NOT NULL DEFAULT TRUE;
