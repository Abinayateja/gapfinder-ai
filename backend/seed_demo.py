"""Create the demo login and (optionally) load the sample Physics material.

    cd backend && python seed_demo.py            # demo user + sample data
    cd backend && python seed_demo.py --user-only
"""
import sys

import diagnostic
from database import BASE_DIR, DEMO_EMAIL, DEMO_PASSWORD, Document, SessionLocal, User, init_db
from ingestion import ingest_document

SAMPLE = [("Physics_Syllabus.txt", "syllabus"), ("Physics_Notes.txt", "study_material"),
          ("Physics_Past_Papers.txt", "past_paper")]


def main():
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=DEMO_EMAIL).first()
        print(f"Demo user ready: {DEMO_EMAIL} / {DEMO_PASSWORD}")
        if "--user-only" in sys.argv:
            return
        have = {d.filename for d in db.query(Document).filter_by(user_id=user.id)}
        for name, dtype in SAMPLE:
            if name not in have:
                ingest_document(db, user.id, name, dtype, (BASE_DIR / "sample_data" / name).read_bytes())
                print(f"  loaded {name} as {dtype}")
        print("  topic map:", diagnostic.build_topic_map(db, user.id))
    finally:
        db.close()


if __name__ == "__main__":
    main()
