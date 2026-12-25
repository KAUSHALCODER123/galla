-- The shopkeeper's own voice, kept only with a separate permission and deleted after 30 days.
CREATE TABLE voice_notes (
  utterance_id UUID PRIMARY KEY,
  shop_id UUID NOT NULL REFERENCES shops (id),
  mime TEXT NOT NULL,
  audio BYTEA NOT NULL,
  delete_after TIMESTAMPTZ NOT NULL,
  FOREIGN KEY (shop_id, utterance_id) REFERENCES utterances (shop_id, id)
);
CREATE INDEX voice_notes_to_delete ON voice_notes (delete_after);

ALTER TABLE consents DROP CONSTRAINT consents_kind_check;
ALTER TABLE consents ADD CONSTRAINT consents_kind_check CHECK (kind IN ('data_use', 'voice_recording', 'keep_voice'));
