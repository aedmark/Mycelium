import os
import tempfile

from lichen.engine import LichenEngine

# A manual smoke run must not read or overwrite the active adventure save.
smoke_db = os.path.join(tempfile.mkdtemp(prefix="lichen-smoke-"), "smoke.db")
engine = LichenEngine(db_path=smoke_db)
print(engine.process_input("/inventory"))
print("="*40)
print(engine.process_input("I walk bravely into the darkness."))
print("="*40)
print(engine.process_input("/look"))
