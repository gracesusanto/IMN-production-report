import csv
import io
import os
import zipfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_URL", "sqlite://")  # backup.py binds a session on import

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.cmd.backup_csv import backup
from app.model import models

T0 = datetime(2026, 11, 1, tzinfo=timezone.utc)


def ids(data, name):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return sorted(r["id"] for r in csv.DictReader(io.StringIO(z.read(name).decode()), delimiter=";"))


def test_export_zip_full_and_since():
    engine = create_engine("sqlite:///:memory:")
    models.Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add_all([models.Mesin(id="MC-1", name="A-P1"), models.Operator(id="OP-1", nik="1", name="Ani")])
    for i, t in enumerate([T0, T0 + timedelta(hours=1), T0 + timedelta(days=5), T0 + timedelta(days=10), T0 + timedelta(days=11)], 1):
        db.add(models.MesinLog(id=i, mesin_id="MC-1", operator_id="OP-1", timestamp=t))
    db.flush()
    db.add_all([
        models.ActivityMesin(id=1, mesin_id="MC-1", operator_id="OP-1", start_time_id=1, stop_time_id=2),  # old, stopped
        models.ActivityMesin(id=2, mesin_id="MC-1", operator_id="OP-1", start_time_id=3, stop_time_id=4),  # started long ago, stopped recently
        models.ActivityMesin(id=3, mesin_id="MC-1", operator_id="OP-1", start_time_id=5),  # new, still open
    ])
    db.commit()
    db.query(models.ActivityMesin).update({"time_created": T0, "time_updated": None})
    db.commit()

    full = backup.export_zip(db)
    assert ids(full, "ActivityMesin.csv") == ["1", "2", "3"]
    assert ids(full, "MesinLog.csv") == ["1", "2", "3", "4", "5"]

    part = backup.export_zip(db, T0 + timedelta(days=9))
    assert ids(part, "ActivityMesin.csv") == ["2", "3"]
    assert ids(part, "MesinLog.csv") == ["3", "4", "5"]
    assert len(ids(part, "Mesin.csv")) == 1  # masters always complete

    with zipfile.ZipFile(io.BytesIO(backup.export_zip(db, T0 + timedelta(days=30)))) as z:
        assert z.read("ActivityMesin.csv") == b""
