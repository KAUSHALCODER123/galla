ALTER TABLE shops DROP CONSTRAINT shops_language_check;
ALTER TABLE shops ADD CONSTRAINT shops_language_check
  CHECK (language IN ('hi-Latn', 'hi', 'en', 'bn', 'gu', 'kn', 'ml', 'mr', 'od', 'pa', 'ta', 'te'));
