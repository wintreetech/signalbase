import argparse
import os
from getpass import getpass

from email_validator import validate_email
from sqlalchemy import select

from app.core.database import transaction
from app.core.security import PASSWORDS, audit, check_password
from app.models import User

parser = argparse.ArgumentParser(description="Create or promote a Signalbase operator.")
parser.add_argument("email", nargs="?")
parser.add_argument("--from-env", action="store_true", help="Read the bootstrap account from environment variables.")
args = parser.parse_args()

password = ""
if args.from_env:
    if args.email:
        parser.error("Use either an email argument or --from-env.")
    email = os.environ.get("SIGNALBASE_ADMIN_EMAIL", "").strip()
    password = os.environ.get("SIGNALBASE_ADMIN_PASSWORD", "")
    if not email and not password:
        raise SystemExit(0)
    if not email or not 12 <= len(password) <= 128:
        parser.error("Set SIGNALBASE_ADMIN_EMAIL and a 12–128 character SIGNALBASE_ADMIN_PASSWORD.")
else:
    if not args.email:
        parser.error("Provide an email address or use --from-env.")
    email = args.email

email = validate_email(email, check_deliverability=False).normalized.lower()
with transaction() as db:
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        name = "Signalbase Operator"
        if not args.from_env:
            name = input("Name: ").strip()
            password = getpass("Password: ")
            if not name or len(name) > 120 or not 12 <= len(password) <= 128 or password != getpass("Repeat password: "):
                parser.error("Provide a name and matching passwords of 12–128 characters.")
        user = User(email=email, name=name, password_hash=PASSWORDS.hash(password), verified=True)
        db.add(user)
        db.flush()
    elif args.from_env:
        if user.super_admin:
            raise SystemExit(0)
        if not check_password(user.password_hash, password):
            parser.error("The bootstrap password must match the existing account password.")
    user.super_admin = True
    user.suspended = False
    audit(db, "platform.operator_granted", target=user.id)
print("Super administrator access granted.")
