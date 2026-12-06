import os

# Test configuration: dashboard auth on, webhook secret on, no Supabase (in-memory store), no notification webhook.
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DASHBOARD_PASSWORD", "test-password-123")
os.environ.setdefault("SESSION_SECRET", "x" * 40)
os.environ.setdefault("VAPI_WEBHOOK_SECRET", "test-webhook-secret")
os.environ.pop("SUPABASE_URL", None)
os.environ.pop("SUPABASE_SERVICE_ROLE_KEY", None)
os.environ.pop("TEAM_NOTIFY_WEBHOOK_URL", None)
