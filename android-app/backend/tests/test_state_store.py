from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from market_data import MockMarketProvider  # noqa: E402


class TestStateStore(unittest.TestCase):
    def test_device_state_persists_across_providers(self) -> None:
        tmp = Path("state_test_tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True, exist_ok=True)
        db = str(tmp / "state.sqlite3")
        try:
            p1 = MockMarketProvider(state_db=db)
            p1.add_watch("device-p", "688981")
            p1.add_alert("device-p", "600519", "price_above", 1.0)
            p1.register_push("device-p", "d1", "push-token", "fcm")
            notes = p1.pending_notifications("device-p")
            self.assertTrue(notes)
            note_id = notes[0]["id"]
            p1._store.close()  # type: ignore[union-attr]

            p2 = MockMarketProvider(state_db=db)
            codes = [x["code"] for x in p2.watchlist("device-p")]
            self.assertIn("688981", codes)
            self.assertEqual(p2.push_target("device-p"), ("push-token", "fcm"))
            pending2 = p2.pending_notifications("device-p")
            self.assertIn(note_id, [n["id"] for n in pending2])
            p2.ack_notification("device-p", note_id)
            p2._store.close()  # type: ignore[union-attr]

            p3 = MockMarketProvider(state_db=db)
            pending3 = p3.pending_notifications("device-p")
            self.assertNotIn(note_id, [n["id"] for n in pending3])
            p3._store.close()  # type: ignore[union-attr]
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
