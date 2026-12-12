import os, secrets, sqlite3, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app as umess

# Manager account for tests is created from the environment, exactly like
# a real deployment — there is no default manager password in the app.
MANAGER_ID = "test_manager"
MANAGER_PW = secrets.token_urlsafe(18)
STUDENT_PW = secrets.token_urlsafe(12)


class Client:
    """Test client wrapper that sends the CSRF token like the real JS."""
    def __init__(self, raw):
        self.raw = raw

    def _headers(self):
        token = self.raw.get("/api/csrf").get_json()["csrf_token"]
        return {"X-CSRF-Token": token}

    def get(self, *a, **k):
        return self.raw.get(*a, **k)

    def post(self, *a, **k):
        k.setdefault("headers", self._headers())
        return self.raw.post(*a, **k)

    def put(self, *a, **k):
        k.setdefault("headers", self._headers())
        return self.raw.put(*a, **k)

    def delete(self, *a, **k):
        k.setdefault("headers", self._headers())
        return self.raw.delete(*a, **k)


def make_client():
    fd, path = tempfile.mkstemp(suffix=".db"); os.close(fd); os.unlink(path)
    umess.app.config["DB_PATH"] = path
    umess.app.config["BACKUP_DIR"] = tempfile.mkdtemp()
    umess.app.config["TESTING"] = True
    umess.app.config["RATE_LIMIT_MAX"] = 5
    umess.app.config["RATE_LIMIT_WINDOW"] = 300
    umess._rate_attempts.clear()
    os.environ["UMESS_MANAGER_ID"] = MANAGER_ID
    os.environ["UMESS_MANAGER_PASSWORD"] = MANAGER_PW
    os.environ.pop("UMESS_ADMIN_ID", None)
    os.environ.pop("UMESS_ADMIN_PASSWORD", None)
    umess.init_db(path)
    return Client(umess.app.test_client())


def register(c, sid="2610994024", password=STUDENT_PW):
    return c.post("/api/register", json={"student_id": sid, "name": "Test Student",
                                         "password": password})


def login_manager(c):
    return c.post("/api/login", json={"student_id": MANAGER_ID, "password": MANAGER_PW})


def test_register_login_and_anonymous_review():
    c = make_client()
    r = register(c)
    assert r.status_code == 200
    assert r.get_json()["recovery_code"]  # shown once at registration
    assert register(c).status_code == 400  # duplicate Student ID rejected
    r = c.post("/api/reviews", json={"dish": "Dal Makhani", "meal": "Lunch",
                                     "stars": 5, "hygiene": 5, "text": "Great dal today"})
    assert r.status_code == 200
    reviews = c.get("/api/reviews").get_json()["reviews"]
    assert reviews[0]["author"] == "Anonymous student"
    assert reviews[0]["created_at"]


def test_no_default_manager_account():
    c = make_client()
    # No manager/admin/sample login exists unless created via env/CLI.
    # (make_client creates only the env manager above.)
    conn = sqlite3.connect(umess.app.config["DB_PATH"])
    ids = [r[0] for r in conn.execute("SELECT student_id FROM users")]
    conn.close()
    assert ids == [MANAGER_ID], ids
    assert c.post("/api/login", json={"student_id": "manager",
                                      "password": secrets.token_urlsafe(9)}).status_code == 401
    assert c.post("/api/login", json={"student_id": "admin",
                                      "password": secrets.token_urlsafe(9)}).status_code == 401
    # Sample reviews belong to no login account.
    conn = sqlite3.connect(umess.app.config["DB_PATH"])
    assert conn.execute("SELECT COUNT(*) FROM reviews WHERE user_id IS NULL").fetchone()[0] > 0
    conn.close()


def test_password_reset_requires_recovery_code():
    c = make_client()
    code = register(c).get_json()["recovery_code"]
    c.post("/api/logout")
    # Student ID alone must NOT reset the password.
    assert c.post("/api/reset-password", json={
        "student_id": "2610994024", "password": "attacker-pass"}).status_code == 401
    assert c.post("/api/reset-password", json={
        "student_id": "2610994024", "recovery_code": "WRONG-CODE-0000",
        "password": "attacker-pass"}).status_code == 401
    assert c.post("/api/login", json={"student_id": "2610994024",
                                      "password": "attacker-pass"}).status_code == 401
    # Correct code works and rotates to a new code.
    r = c.post("/api/reset-password", json={
        "student_id": "2610994024", "recovery_code": code, "password": "newpass-123"})
    assert r.status_code == 200
    new_code = r.get_json()["recovery_code"]
    assert new_code and new_code != code
    # Old code no longer works.
    assert c.post("/api/reset-password", json={
        "student_id": "2610994024", "recovery_code": code,
        "password": "another-pass"}).status_code == 401
    assert c.post("/api/login", json={"student_id": "2610994024",
                                      "password": "newpass-123"}).status_code == 200
    # Manager can issue a fresh code for a student who lost theirs.
    c.post("/api/logout"); assert login_manager(c).status_code == 200
    issued = c.post("/api/manager/reset-code",
                    json={"student_id": "2610994024"}).get_json()["recovery_code"]
    assert issued
    c.post("/api/logout")
    assert c.post("/api/reset-password", json={
        "student_id": "2610994024", "recovery_code": issued,
        "password": "final-pass-123"}).status_code == 200
    assert c.post("/api/login", json={"student_id": "2610994024",
                                      "password": "final-pass-123"}).status_code == 200


def test_wrong_password_rejected():
    c = make_client(); register(c); c.post("/api/logout")
    assert c.post("/api/login", json={"student_id": "2610994024",
                                      "password": "wrong"}).status_code == 401


def test_csrf_required():
    c = make_client()
    # Mutating request without a CSRF token is rejected...
    r = c.raw.post("/api/register", json={"student_id": "1", "name": "X",
                                          "password": STUDENT_PW})
    assert r.status_code == 403
    # ...and with a wrong token too.
    r = c.raw.post("/api/register", json={"student_id": "1", "name": "X",
                                          "password": STUDENT_PW},
                   headers={"X-CSRF-Token": "not-the-token"})
    assert r.status_code == 403
    # With the real token (wrapper) it works.
    assert register(c).status_code == 200
    assert c.raw.delete("/api/reviews/1").status_code == 403


def test_login_rate_limiting():
    c = make_client(); register(c); c.post("/api/logout")
    umess.app.config["RATE_LIMIT_MAX"] = 3
    umess.app.config["RATE_LIMIT_WINDOW"] = 60
    for _ in range(3):
        assert c.post("/api/login", json={"student_id": "2610994024",
                                          "password": "wrong"}).status_code == 401
    # Next attempt is rate limited, even with the correct password.
    r = c.post("/api/login", json={"student_id": "2610994024", "password": STUDENT_PW})
    assert r.status_code == 429
    assert "Too many" in r.get_json()["error"]


def test_dish_validation():
    c = make_client(); register(c)
    # Unknown dish rejected for reviews and complaints.
    assert c.post("/api/reviews", json={"dish": "Pizza", "meal": "Lunch",
                                        "stars": 5, "text": "x"}).status_code == 400
    # Real dish at the wrong meal rejected (Aloo Paratha is breakfast only).
    assert c.post("/api/reviews", json={"dish": "Aloo Paratha", "meal": "Dinner",
                                        "stars": 5, "text": "x"}).status_code == 400
    assert c.post("/api/complaints", json={"category": "taste", "dish": "Pizza",
                                           "text": "x"}).status_code == 400
    # Case-insensitive valid dish accepted and stored with canonical name.
    assert c.post("/api/reviews", json={"dish": "dal makhani", "meal": "Lunch",
                                        "stars": 4, "text": "Good"}).status_code == 200
    assert c.get("/api/reviews").get_json()["reviews"][0]["dish"] == "Dal Makhani"
    # Suggestions are exempt: new dishes are the whole point.
    assert c.post("/api/suggestions", json={"dish": "Pizza",
                                            "reason": "Friday treat"}).status_code == 200


def test_attendance_date_handling():
    c = make_client(); register(c)
    today = date.today()
    past = (today - timedelta(days=1)).isoformat()
    far = (today + timedelta(days=8)).isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    assert c.post("/api/attendance", json={"date": past, "meal": "Lunch"}).status_code == 400
    assert c.post("/api/attendance", json={"date": far, "meal": "Lunch"}).status_code == 400
    assert c.post("/api/attendance", json={"date": "12-12-2026", "meal": "Lunch"}).status_code == 400
    r = c.post("/api/attendance", json={"date": tomorrow, "meal": "Lunch"})
    assert r.status_code == 200
    assert r.get_json()["date"] == tomorrow
    assert r.get_json()["day"] == umess.DAYS[(today + timedelta(days=1)).weekday()]
    # Duplicate for same student+date+meal rejected; different meal is fine.
    assert c.post("/api/attendance", json={"date": tomorrow, "meal": "Lunch"}).status_code == 409
    assert c.post("/api/attendance", json={"date": tomorrow, "meal": "Dinner"}).status_code == 200
    counts = c.get("/api/attendance").get_json()["attendance"]
    entry = [a for a in counts if a["date"] == tomorrow and a["meal"] == "Lunch"][0]
    assert entry["count"] == 1 and entry["day"]


def test_agree_once_only_and_leaderboard_changes():
    c = make_client(); register(c)
    before = {x["dish"]: x for x in c.get("/api/leaderboard").get_json()["leaderboard"]}
    rid = c.get("/api/reviews").get_json()["reviews"][0]["id"]
    assert c.post(f"/api/reviews/{rid}/agree").status_code == 200
    assert c.post(f"/api/reviews/{rid}/agree").status_code == 409  # second Agree rejected
    for _ in range(3):
        c.post("/api/reviews", json={"dish": "Dal Makhani", "meal": "Lunch",
                                     "stars": 5, "text": "Dal improved a lot"})
    after = {x["dish"]: x for x in c.get("/api/leaderboard").get_json()["leaderboard"]}
    assert after["Dal Makhani"]["rating"] > before["Dal Makhani"]["rating"]
    assert after["Dal Makhani"]["count"] == before["Dal Makhani"]["count"] + 3


def test_manager_menu_crud_persists_and_notifies():
    c = make_client(); register(c)
    # student cannot do manager actions
    assert c.post("/api/manager/dishes", json={"day": "Mon", "meal": "Lunch",
                                               "name": "Hacked Dish"}).status_code == 403
    assert c.post("/api/manager/backup").status_code == 403
    c.post("/api/logout")
    assert login_manager(c).get_json()["role"] == "manager"
    r = c.post("/api/manager/dishes", json={"day": "Mon", "meal": "Lunch", "name": "Masala Dosa",
                                            "ingredients": "Rice, urad dal, potato",
                                            "masalas": "Mustard seeds"})
    assert r.status_code == 200; item_id = r.get_json()["id"]
    menu = c.get("/api/menu?day=Mon").get_json()["menu"]["Lunch"]["dishes"]
    assert any(d["name"] == "Masala Dosa" for d in menu)
    assert c.put(f"/api/manager/dishes/{item_id}",
                 json={"name": "Masala Dosa Special", "available": 0}).status_code == 200
    menu = c.get("/api/menu?day=Mon").get_json()["menu"]["Lunch"]["dishes"]
    edited = [d for d in menu if d["id"] == item_id][0]
    assert edited["name"] == "Masala Dosa Special" and edited["available"] is False
    assert c.delete(f"/api/manager/dishes/{item_id}").status_code == 200
    menu = c.get("/api/menu?day=Mon").get_json()["menu"]["Lunch"]["dishes"]
    assert not any(d["id"] == item_id for d in menu)
    activity = c.get("/api/manager/activity").get_json()["activity"]
    assert any("Masala Dosa" in a["action"] for a in activity)
    c.post("/api/logout")
    c.post("/api/login", json={"student_id": "2610994024", "password": STUDENT_PW})
    notifs = c.get("/api/notifications").get_json()
    assert notifs["unread"] >= 1
    assert any("Menu change" in n["text"] for n in notifs["notifications"])


def test_complaint_flow_and_suggestions():
    c = make_client(); register(c)
    r = c.post("/api/complaints", json={"category": "undercooked", "dish": "Rajmah Raseela",
                                        "text": "Rajmah was hard"})
    assert r.status_code == 200; cid = r.get_json()["id"]
    assert c.get("/api/complaints").get_json()["complaints"][0]["status"] == "open"
    c.post("/api/logout"); login_manager(c)
    assert c.post(f"/api/complaints/{cid}/status", json={"status": "resolved"}).status_code == 200
    c.post("/api/logout")
    c.post("/api/login", json={"student_id": "2610994024", "password": STUDENT_PW})
    assert c.get("/api/complaints").get_json()["complaints"][0]["status"] == "resolved"
    sid = c.post("/api/suggestions", json={"dish": "Masala Dosa", "reason": "Popular"}).get_json()["id"]
    assert c.post(f"/api/suggestions/{sid}/vote").status_code == 200
    assert c.post(f"/api/suggestions/{sid}/vote").status_code == 409


def test_database_backup():
    c = make_client(); register(c); c.post("/api/logout"); login_manager(c)
    r = c.post("/api/manager/backup")
    assert r.status_code == 200
    backup_path = os.path.join(umess.app.config["BACKUP_DIR"], r.get_json()["backup"])
    assert os.path.isfile(backup_path)
    conn = sqlite3.connect(backup_path)
    tables = {row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"users", "reviews", "menu_items", "attendance"} <= tables
    assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] >= 2
    conn.close()
    # Direct helper (used by backup_db.py / CLI) also works and prunes.
    for _ in range(3):
        umess.backup_database(keep=2)
    kept = [f for f in os.listdir(umess.app.config["BACKUP_DIR"]) if f.endswith(".db")]
    assert len(kept) == 2


def test_real_menu_and_timings_seeded():
    c = make_client()
    mon = c.get("/api/menu?day=Mon").get_json()
    mon_lunch = [d["name"] for d in mon["menu"]["Lunch"]["dishes"]]
    assert "Dal Makhani" in mon_lunch and "Seasonal Mix Vegetable" in mon_lunch
    mon_dinner = [d["name"] for d in mon["menu"]["Dinner"]["dishes"]]
    assert "Paneer Adaraki / Paneer Lababdar" in mon_dinner
    assert "Tikki Chaat / Vegetable Pasta" in \
        [d["name"] for d in mon["menu"]["Snacks"]["dishes"]]
    sun = c.get("/api/menu?day=Sun").get_json()
    assert "Rajmah Masala" in [d["name"] for d in sun["menu"]["Dinner"]["dishes"]]
    # No old sample-menu dishes anywhere in the seeded week.
    all_names = []
    for day in umess.DAYS:
        menu = c.get(f"/api/menu?day={day}").get_json()["menu"]
        all_names += [d["name"] for meal in menu.values() for d in meal["dishes"]]
    assert "Paneer Butter Masala" not in all_names
    assert "Jeera Rice" not in all_names
    # Working-day vs holiday (Sat/Sun) timings differ, per the NGH board.
    assert mon["day_type"] == "working"
    assert mon["menu"]["Breakfast"]["timing"] == "07:30 AM to 10:00 AM"
    assert mon["menu"]["Snacks"]["timing"] == "03:45 PM to 05:00 PM"
    assert mon["menu"]["Dinner"]["timing"] == "07:30 PM to 10:15 PM"
    assert sun["day_type"] == "holiday"
    assert sun["menu"]["Breakfast"]["timing"] == "08:00 AM to 09:30 AM"
    assert sun["menu"]["Lunch"]["timing"] == "12:30 PM to 02:30 PM"
    assert sun["menu"]["Snacks"]["timing"] == "05:00 PM to 05:30 PM"
    assert sun["menu"]["Dinner"]["timing"] == "07:30 PM to 09:00 PM"
    sat = c.get("/api/menu?day=Sat").get_json()
    assert sat["day_type"] == "holiday"
    # Schedule exposes both timing sets, labelled.
    sched = c.get("/api/schedule").get_json()
    assert sched["timings"]["working"]["Lunch"]["timing"] == "12:00 PM to 02:30 PM"
    assert sched["timings"]["holiday"]["Lunch"]["timing"] == "12:30 PM to 02:30 PM"
    assert "Saturday" in sched["timing_labels"]["holiday"]
    assert any("alternative week" in n for n in sched["menu_notes"])
    # Allergy labels from basic ingredients: egg and peanut are flagged.
    fri_dinner = {d["name"]: d for d in
                  c.get("/api/menu?day=Fri").get_json()["menu"]["Dinner"]["dishes"]}
    assert "Egg" in fri_dinner["Egg Curry"]["allergens"]
    assert "Vegetarian" not in fri_dinner["Egg Curry"]["allergens"]
    sun_snacks = {d["name"]: d for d in sun["menu"]["Snacks"]["dishes"]}
    assert "Peanut" in sun_snacks["Biscuits / Peanut Chaat"]["allergens"]
    # Seed reviews reference real dishes only.
    board = {x["dish"] for x in c.get("/api/leaderboard").get_json()["leaderboard"]}
    assert board <= set(all_names), board - set(all_names)


def test_reset_menu_preserves_accounts():
    c = make_client(); register(c)
    # Dirty the menu/timings like an old install would have.
    conn = sqlite3.connect(umess.app.config["DB_PATH"])
    conn.execute("DELETE FROM menu_items")
    conn.execute("INSERT INTO menu_items(day,meal,name,ingredients,masalas) "
                 "VALUES('Mon','Lunch','Old Sample Dish','x','y')")
    conn.execute("UPDATE meal_timings SET timing='1:00 AM to 2:00 AM'")
    conn.commit(); conn.close()
    umess.reset_menu(umess.app.config["DB_PATH"])
    mon = c.get("/api/menu?day=Mon").get_json()
    names = [d["name"] for meal in mon["menu"].values() for d in meal["dishes"]]
    assert "Dal Makhani" in names and "Old Sample Dish" not in names
    assert mon["menu"]["Breakfast"]["timing"] == "07:30 AM to 10:00 AM"
    # Registered student and manager accounts survive the reset.
    c.post("/api/logout")
    assert c.post("/api/login", json={"student_id": "2610994024",
                                      "password": STUDENT_PW}).status_code == 200
    c.post("/api/logout")
    assert login_manager(c).status_code == 200
    # Manager timing edit applies to one day-type only.
    assert c.post("/api/manager/timings", json={
        "day_type": "holiday", "meal": "Snacks",
        "timing": "05:00 PM to 06:00 PM"}).status_code == 200
    sun = c.get("/api/menu?day=Sun").get_json()
    mon = c.get("/api/menu?day=Mon").get_json()
    assert sun["menu"]["Snacks"]["timing"] == "05:00 PM to 06:00 PM"
    assert mon["menu"]["Snacks"]["timing"] == "03:45 PM to 05:00 PM"


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn(); print("PASS", name)
    print("All tests passed.")
