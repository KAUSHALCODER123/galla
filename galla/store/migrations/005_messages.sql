ALTER TABLE utterances DROP CONSTRAINT utterances_channel_check;
ALTER TABLE utterances ADD CONSTRAINT utterances_channel_check
  CHECK (channel IN ('app_voice', 'app_text', 'browser_call', 'phone_call', 'bill', 'message'));
