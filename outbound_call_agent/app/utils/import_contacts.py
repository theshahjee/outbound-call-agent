import csv
import uuid
from pathlib import Path
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models.contacts import Contact


async def import_contacts_from_csv(db: AsyncSession, csv_file: str):
    """
    Import contacts from a CSV file into the database.
    """
    file_path = Path(csv_file)
    if not file_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_file}")

    with open(file_path, newline='', encoding="utf-8") as f:
        reader = csv.DictReader(f)

        contacts_to_add = []
        for row in reader:
            contact = Contact(
                id=uuid.uuid4(),
                full_name=row.get("FullName"),
                home_phone=row.get("home"),
                mobile_phone=row.get("mobile"),
                email=row.get("email").strip(),
                address=row.get("Address"),
                city=row.get("City"),
                state=row.get("State"),
            )
            contacts_to_add.append(contact)

        db.add_all(contacts_to_add)
        await db.commit()

    return len(contacts_to_add)
