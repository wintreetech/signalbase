import argparse
from getpass import getpass

from email_validator import validate_email
from sqlalchemy import select

from app.core.database import transaction
from app.core.security import PASSWORDS, audit
from app.models import User

parser = argparse.ArgumentParser(description="Create or promote a Signalbase operator.")
parser.add_argument("email")
args = parser.parse_args()
email = validate_email(args.email, check_deliverability=False).normalized.lower()
with transaction() as db:
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        name = input("Name: ").strip()
        password = getpass("Password: ")
        if not name or len(name) > 120 or len(password) < 12 or len(password) > 128 or password != getpass("Repeat password: "):
            parser.error("Provide a name and matching passwords of 12–128 characters.")
        user = User(email=email, name=name, password_hash=PASSWORDS.hash(password), verified=True)
        db.add(user)
        db.flush()
    user.super_admin = True
    user.suspended = False
    audit(db, "platform.operator_granted", target=user.id)
print("Super administrator access granted.")
