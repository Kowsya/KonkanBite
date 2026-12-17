"""Check your email settings:  python -m backend.email_check you@example.com"""
import json
import sys

from .services import email_service

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps(email_service.smtp_status(), indent=2))
        print("\nTo send a real test message run:  python -m backend.email_check you@example.com")
    else:
        result = email_service.send_test_email(sys.argv[1])
        print(json.dumps(result, indent=2))
        sys.exit(0 if result["ok"] else 1)
