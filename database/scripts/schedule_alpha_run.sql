-- Starts the "Daily Option System Run" GitHub workflow from Supabase, Mon-Fri 15:30 UTC
-- (10:30 AM EST / 11:30 AM EDT, inside the 9:30-16:00 ET options session).
-- Not a migration: it needs a secret and Supabase-only extensions. Run once in the SQL Editor.
--
-- First add a Vault secret named github_dispatch_token: a fine-grained GitHub token for this
-- repository only, with Actions read and write. The job stops working when the token expires.
-- Update "ref" below if the default branch changes.

create extension if not exists pg_cron;
create extension if not exists pg_net;

select cron.schedule(
  'alpha-daily-run',
  '30 15 * * 1-5',
  $job$
  select net.http_post(
    url := 'https://api.github.com/repos/stridealytics/stride-alytics/actions/workflows/alpha-daily-run.yml/dispatches',
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || (select decrypted_secret from vault.decrypted_secrets where name = 'github_dispatch_token'),
      'Accept', 'application/vnd.github+json',
      'User-Agent', 'supabase-cron',
      'Content-Type', 'application/json'
    ),
    body := '{"ref":"feature/main-implementation"}'::jsonb
  );
  $job$
);

-- Check the last replies (204 or 200 means GitHub accepted the request):
--   select status_code, content, error_msg from net._http_response order by id desc limit 5;
-- Remove the job:
--   select cron.unschedule('alpha-daily-run');
