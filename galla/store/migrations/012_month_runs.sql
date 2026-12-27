-- Runs of the monthly summary at Sarvam. Nothing here is part of the khata.
CREATE TABLE month_runs (
  id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  month TEXT NOT NULL,
  totals JSONB NOT NULL, -- our own, worked out from the same rows that were sent
  state TEXT NOT NULL DEFAULT 'working' CHECK (state IN ('working', 'done', 'wrong', 'down')),
  session TEXT, -- at Sarvam. Empty again once it is deleted there
  turn TEXT,
  pdf BYTEA, -- only a page that agreed with our totals, for one day
  started_at TIMESTAMPTZ NOT NULL,
  shop_day DATE NOT NULL
);
CREATE INDEX month_runs_by_shop ON month_runs (shop_id, started_at DESC);
