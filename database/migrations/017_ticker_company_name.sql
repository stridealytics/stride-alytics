-- Company name per ticker, shown beside the symbol in the app. Filled once by the alpha daily run.

ALTER TABLE ticker_universe
    ADD COLUMN IF NOT EXISTS company_name TEXT;
