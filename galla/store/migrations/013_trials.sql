CREATE TABLE trials (
  shop_id UUID PRIMARY KEY REFERENCES shops(id) ON DELETE CASCADE,
  consent_version TEXT NOT NULL,
  consented_at TIMESTAMPTZ NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('test', 'participant')),
  role TEXT CHECK (role IN ('dukaandaar', 'dost', 'ghar se')),
  feedback TEXT,
  daily TEXT CHECK (daily IN ('haan', 'nahi', 'pata nahi')),
  finished_at TIMESTAMPTZ
);

CREATE TABLE trial_tasks (
  shop_id UUID NOT NULL REFERENCES trials(shop_id) ON DELETE CASCADE,
  task INT NOT NULL CHECK (task BETWEEN 1 AND 3),
  started_at TIMESTAMPTZ NOT NULL,
  entry_cutoff TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  stuck TEXT[] NOT NULL DEFAULT '{}',
  done BOOLEAN,
  seconds INT CHECK (seconds >= 0),
  PRIMARY KEY (shop_id, task),
  CHECK ((done IS NULL) = (seconds IS NULL))
);
