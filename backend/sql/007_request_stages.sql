-- Human-assistance request stages: allow 'pending' while a team alert is being sent (so an interrupted delivery never looks delivered).
-- Additive and idempotent. Run after 006_vapi_integration.sql.
-- The displayed stage (Recorded / Notification pending / Notification delivered / Staff assigned / Callback scheduled / Resolved / Closed)
-- is derived in the API from status, notification_status, assigned_to and callback_scheduled_at; it is not stored.

alter table assistance_requests drop constraint if exists assistance_requests_notification_status_check;
alter table assistance_requests add constraint assistance_requests_notification_status_check
  check (notification_status in ('not_configured','pending','delivered','failed'));
alter table assistance_requests add column if not exists notification_error text;
alter table assistance_requests add column if not exists notification_attempted_at timestamptz;
