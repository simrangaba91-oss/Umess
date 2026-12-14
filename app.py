"""
UMess — Your Smart Mess Companion (fully working Python version)
Flask + SQLite. Run: pip install -r requirements.txt && python3 app.py
Then open http://127.0.0.1:5000

Security: there are NO default manager/admin/student accounts and no
hardcoded secret. Create the first manager with environment variables
(UMESS_MANAGER_ID + UMESS_MANAGER_PASSWORD) or:
    python3 app.py create-manager
Set UMESS_SECRET for deployment (see README.txt). Debug is off unless
UMESS_DEBUG=1. Database backup: python3 app.py backup\nReal menu/timings in an existing DB: python3 app.py reset-menu
"""
import getpass, os, secrets, sqlite3, string, sys, time
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
_secret = os.environ.get("UMESS_SECRET")
if not _secret:
    _secret = secrets.token_hex(32)
    print("WARNING: UMESS_SECRET is not set, so an ephemeral random secret "
          "is being used and sessions will reset on restart. Set UMESS_SECRET "
          "for deployment, e.g. generate one with: "
          "python3 -c \"import secrets; print(secrets.token_hex(32))\"",
          file=sys.stderr)
app.secret_key = _secret
app.config["DB_PATH"] = os.environ.get("UMESS_DB", os.path.join(BASE, "umess.db"))
app.config["BACKUP_DIR"] = os.environ.get("UMESS_BACKUP_DIR", os.path.join(BASE, "backups"))
app.config["RATE_LIMIT_MAX"] = int(os.environ.get("UMESS_RATE_LIMIT_MAX", "5"))
app.config["RATE_LIMIT_WINDOW"] = int(os.environ.get("UMESS_RATE_LIMIT_WINDOW", "300"))
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("UMESS_COOKIE_SECURE") == "1")
DAYS = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
MEALS = ["Breakfast","Lunch","Snacks","Dinner"]
# ---------- real menu & timings (Chitkara University / NGH Hostel Mess) ----------
# Timings differ on working days vs holidays (including Saturday & Sunday).
DAY_TYPES = ["working", "holiday"]
DAY_TYPE_LABELS = {"working": "All working days",
                   "holiday": "On holidays / including Saturday & Sunday"}
DEFAULT_TIMINGS = {
 "working": {"Breakfast":("07:30 AM to 10:00 AM",450,600),
             "Lunch":("12:00 PM to 02:30 PM",720,870),
             "Snacks":("03:45 PM to 05:00 PM",945,1020),
             "Dinner":("07:30 PM to 10:15 PM",1170,1335)},
 "holiday": {"Breakfast":("08:00 AM to 09:30 AM",480,570),
             "Lunch":("12:30 PM to 02:30 PM",750,870),
             "Snacks":("05:00 PM to 05:30 PM",1020,1050),
             "Dinner":("07:30 PM to 09:00 PM",1170,1260)},
}
MENU_NOTES = [
 "Menu subject to change on non-availability of items or any other unusual circumstances.",
 "Sick Meal Kit/food will be provided on the basis of the sick meal signed and sealed from the respective hostel.",
 '"/" indicates the item will be served as per availability on the alternative week.',
 "Seasonal vegetables will be given as per availability.",
 "Paneer dish and milk will be served as per the standard portion size.",
]
INGREDIENTS_NOTE = ("Ingredients shown are basic and indicative, worked out from the "
                    "dish name so allergy labels work — they are not the mess's exact recipe.")

# Real weekly menu from the mess board. Each item is a separate dish;
# items with "/" are alternatives served on alternate weeks.
REAL_MENU = {
 "Mon":{"Breakfast":["Poha","Sweet Daliya","Hot Sandwich","Fruit","Milk","Tea"],
        "Lunch":["Dal Makhani","Seasonal Mix Vegetable","Matar Pulao","Whole Wheat Roti","Salad","Raita"],
        "Snacks":["Tikki Chaat / Vegetable Pasta","Tea"],
        "Dinner":["Moong Masoor Dal","Paneer Adaraki / Paneer Lababdar","Steamed Rice","Whole Wheat Roti","Hot Gulab Jamun"]},
 "Tue":{"Breakfast":["Aloo Paratha","Curd","Butter","Tea"],
        "Lunch":["Rajmah Raseela","Aloo Jeera","Steamed Rice","Whole Wheat Roti","Raita","Salad"],
        "Snacks":["Sweet Bun","Tea"],
        "Dinner":["Dal Mughlai","Kadhai Mushroom","Steamed Rice","Whole Wheat Roti","Papad","Mirchi Ka Achar","Onion Salad","Choco Pie / Halwa"]},
 "Wed":{"Breakfast":["Methi / Onion Paratha","Aloo Ki Sabzi","Curd","Tea","Chutney"],
        "Lunch":["Chana Amritsari","Khata Mitha Kadoo","Steamed Rice","Whole Wheat Roti","Chutney","Kulcha","Mix Salad","Boondi Raita"],
        "Snacks":["Burger / Samosa","Tea"],
        "Dinner":["Marwadi Dal Tadka","Masala Nutri Keema","Mirchi Ka Achar","Green Chutney","Steamed Rice","Whole Wheat Roti","Hot Seviyan Kheer"]},
 "Thu":{"Breakfast":["Macroni","Garlic Bread","Sweet Daliya","Tea","Milk","Bread Toast"],
        "Lunch":["Kadhi","Aloo Matter","Steamed Rice","Whole Wheat Roti","Salad"],
        "Snacks":["Nacho Chips","Tea"],
        "Dinner":["Mix Chana Dal","Masala Gobhi","Steamed Rice","Whole Wheat Roti","Papad","Hot Gulab Jamun"]},
 "Fri":{"Breakfast":["Mix Paratha","Chutney","Curd","South Indian Breakfast","Tea"],
        "Lunch":["Dal Palak","Tamatar Aloo Ki Sabzi","Steamed Rice","Whole Wheat Roti","Mix Raita"],
        "Snacks":["Bread Roll / Stuffed Kulcha","Tea"],
        "Dinner":["Matar Paneer / Palak Paneer","Egg Curry","Saboot Masoor Dal","Steamed Rice","Whole Wheat Roti","Rasgulla"]},
 "Sat":{"Breakfast":["Pav Bhaji","Bread Jam","Tea","Hot Sandwich","Choco Flakes","Hot Milk","Fruit"],
        "Lunch":["Kadhai Soya Chaap","Yellow Punjabi Dal Tadka","Steamed Rice","Whole Wheat Roti","Raita","Salad"],
        "Snacks":["Namkeen","Tea"],
        "Dinner":["Aloo Nutri","Saboot Mix Dal","Steamed Rice","Whole Wheat Roti","Mirchi Ka Achar","Flavored Milk"]},
 "Sun":{"Breakfast":["Aloo Chole Ki Sabzi","Halwa","Poori","Tea"],
        "Lunch":["Black Chana","Vegetable Salan / South Indian Aloo","Steamed Rice","Whole Wheat Roti","Raita","Salad"],
        "Snacks":["Biscuits / Peanut Chaat","Tea"],
        "Dinner":["Rajmah Masala","Dry Aloo","Steamed Rice","Whole Wheat Roti","Ladoo"]},
}

def basic_ingredients(name):
    """Short, basic, indicative ingredients from the dish name only.

    The mess board does not list ingredients, so these are the obvious
    main ingredients — enough for allergy/dietary labels to work. They
    are not the mess's exact recipe (see INGREDIENTS_NOTE).
    """
    n = name.lower()
    exact = {
     "tea":"Milk, water, sugar, tea leaves", "milk":"Milk",
     "hot milk":"Milk", "flavored milk":"Milk, sugar, flavouring",
     "curd":"Curd (milk)", "butter":"Butter (milk)", "fruit":"Fruit",
     "salad":"Onion, tomato, cucumber, lemon", "mix salad":"Onion, tomato, cucumber, lemon",
     "onion salad":"Onion, lemon, salt", "raita":"Curd (milk), salt, roasted cumin",
     "mix raita":"Curd (milk), vegetables, salt", "boondi raita":"Curd (milk), boondi (gram flour), salt",
     "chutney":"Coriander, mint, green chilli, lemon", "green chutney":"Coriander, mint, green chilli, lemon",
     "mirchi ka achar":"Green chilli, mustard oil, spices",
     "steamed rice":"Rice, water, salt", "matar pulao":"Rice, peas, onion, whole spices",
     "whole wheat roti":"Whole wheat flour, water, salt",
     "egg curry":"Egg, onion, tomato, oil, basic spices",
     "biscuits / peanut chaat":"Biscuits (wheat flour, milk, sugar) / peanut, onion, tomato, chaat masala",
     "hot gulab jamun":"Milk solids, wheat flour, sugar syrup",
     "rasgulla":"Milk (chenna), sugar syrup", "ladoo":"Gram flour, ghee (milk), sugar",
     "halwa":"Semolina (wheat), ghee (milk), sugar",
     "choco pie / halwa":"Chocolate, wheat flour, milk, sugar / semolina (wheat), ghee (milk), sugar",
     "hot seviyan kheer":"Vermicelli (wheat), milk, sugar, cardamom",
     "choco flakes":"Corn flakes, cocoa, sugar",
     "nacho chips":"Corn chips, salt, spices", "namkeen":"Gram flour, oil, spices, salt",
     "papad":"Lentil flour, salt, spices",
     "sweet daliya":"Broken wheat, milk, sugar",
     "poha":"Flattened rice, onion, curry leaves, turmeric",
     "macroni":"Macaroni pasta (wheat), vegetables, tomato, basic spices",
     "garlic bread":"Bread (wheat), butter (milk), garlic",
     "bread toast":"Bread (wheat), butter (milk)", "bread jam":"Bread (wheat), jam",
     "hot sandwich":"Bread (wheat), vegetables, butter (milk)",
     "sweet bun":"Bun (wheat flour, milk, sugar)",
     "burger / samosa":"Burger bun (wheat), potato patty / maida (wheat), potato, peas, oil",
     "tikki chaat / vegetable pasta":"Potato tikki, curd (milk), chutney / pasta (wheat), vegetables, tomato",
     "bread roll / stuffed kulcha":"Bread (wheat), potato / kulcha (wheat flour), potato, spices",
     "pav bhaji":"Pav (wheat flour, butter/milk), potato, mixed vegetables, tomato, pav bhaji masala",
     "poori":"Wheat flour, oil, salt", "kulcha":"Wheat flour, curd (milk), salt",
     "south indian breakfast":"Rice, urad dal, vegetables, curry leaves",
    }
    if n in exact: return exact[n]
    if "paneer" in n: return "Paneer (milk), onion, tomato, oil, basic spices"
    if "paratha" in n: return "Wheat flour, vegetable filling, oil, salt"
    if "dal" in n or "rajmah" in n or "chana" in n or "kadhi" in n:
        return "Lentils/beans, onion, tomato, oil, basic spices"
    if "aloo" in n: return "Potato, onion, tomato, oil, basic spices"
    if "soya" in n or "nutri" in n: return "Soya, onion, tomato, oil, basic spices"
    if "mushroom" in n: return "Mushroom, onion, capsicum, tomato, basic spices"
    if "gobhi" in n: return "Cauliflower, onion, tomato, oil, basic spices"
    if "kadoo" in n: return "Pumpkin, onion, tomato, oil, basic spices"
    if "vegetable" in n or "sabzi" in n or "salan" in n:
        return "Mixed vegetables, onion, tomato, oil, basic spices"
    return "Main ingredient as named, onion, tomato, oil, basic spices"

def basic_masalas(name):
    n = name.lower()
    if n in ("tea","milk","hot milk","flavored milk","curd","butter","fruit",
             "bread jam","bread toast","choco flakes","steamed rice",
             "whole wheat roti","poori","salad","mix salad","onion salad"):
        return "—"
    return "Basic spices (indicative)"

def seed_menu_items(conn):
    for day, meals in REAL_MENU.items():
        for meal, dishes in meals.items():
            for name in dishes:
                conn.execute(
                    "INSERT INTO menu_items(day,meal,name,ingredients,masalas) VALUES(?,?,?,?,?)",
                    (day, meal, name, basic_ingredients(name), basic_masalas(name)))

def seed_timings(conn):
    for day_type, meals in DEFAULT_TIMINGS.items():
        for meal, (t, s, e) in meals.items():
            conn.execute("INSERT INTO meal_timings(day_type,meal,timing,start_min,end_min) "
                         "VALUES(?,?,?,?,?)", (day_type, meal, t, s, e))

# Seed reviews reference real menu dishes only (user_id NULL, no login).
SAMPLE_REVIEWS=[
 ("Paneer Adaraki / Paneer Lababdar","Dinner",5,5,"Paneer was fresh and properly spiced. Best dinner this week."),
 ("Paneer Adaraki / Paneer Lababdar","Dinner",5,4,"Paneer gravy was tasty."),
 ("Paneer Adaraki / Paneer Lababdar","Dinner",4,4,"Good paneer, a little spicy."),
 ("Aloo Paratha","Breakfast",5,5,"Parathas were fresh and tasty."),
 ("Aloo Paratha","Breakfast",4,4,"Good breakfast."),
 ("Dal Makhani","Lunch",4,4,"Dal Makhani was creamy and well cooked."),
 ("Rajmah Raseela","Lunch",3,3,"Rajmah was average today."),
 ("Rajmah Raseela","Lunch",2,3,"Rajmah was undercooked."),
 ("Marwadi Dal Tadka","Dinner",2,3,"Dal was too salty."),
 ("Marwadi Dal Tadka","Dinner",2,2,"Dal was watery today."),
 ("Marwadi Dal Tadka","Dinner",3,3,"Dal was okay.")]

# ---------- db ----------
def db():
    if "db" not in g:
        g.db=sqlite3.connect(app.config["DB_PATH"]); g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db
@app.teardown_appcontext
def close_db(e=None):
    d=g.pop("db",None)
    if d: d.close()
def now(): return datetime.now().isoformat(timespec="seconds")
def init_db(path=None):
    conn=sqlite3.connect(path or app.config["DB_PATH"]); conn.row_factory=sqlite3.Row
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,student_id TEXT UNIQUE NOT NULL,name TEXT,password_hash TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'student',created_at TEXT,recovery_code_hash TEXT);
    CREATE TABLE IF NOT EXISTS menu_items(id INTEGER PRIMARY KEY,day TEXT,meal TEXT,name TEXT,ingredients TEXT,masalas TEXT,available INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS meal_timings(day_type TEXT,meal TEXT,timing TEXT,start_min INTEGER,end_min INTEGER,PRIMARY KEY(day_type,meal));
    CREATE TABLE IF NOT EXISTS meal_status(day TEXT,meal TEXT,cancelled INTEGER DEFAULT 0,announcement TEXT,PRIMARY KEY(day,meal));
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),dish TEXT,meal TEXT,stars INTEGER,hygiene INTEGER,text TEXT,created_at TEXT,hidden INTEGER DEFAULT 0,reported INTEGER DEFAULT 0,manager_response TEXT,status TEXT DEFAULT 'open');
    CREATE TABLE IF NOT EXISTS agrees(review_id INTEGER,user_id INTEGER,PRIMARY KEY(review_id,user_id));
    CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER,text TEXT,is_read INTEGER DEFAULT 0,created_at TEXT);
    CREATE TABLE IF NOT EXISTS complaints(id INTEGER PRIMARY KEY,user_id INTEGER,category TEXT,dish TEXT,text TEXT,status TEXT DEFAULT 'open',created_at TEXT);
    CREATE TABLE IF NOT EXISTS waste_reports(id INTEGER PRIMARY KEY,user_id INTEGER,kind TEXT,meal TEXT,details TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS attendance(id INTEGER PRIMARY KEY,user_id INTEGER,day TEXT,meal TEXT,date TEXT,UNIQUE(user_id,date,meal));
    CREATE TABLE IF NOT EXISTS suggestions(id INTEGER PRIMARY KEY,user_id INTEGER,dish TEXT,reason TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS suggestion_votes(suggestion_id INTEGER,user_id INTEGER,PRIMARY KEY(suggestion_id,user_id));
    CREATE TABLE IF NOT EXISTS activity_log(id INTEGER PRIMARY KEY,actor TEXT,action TEXT,created_at TEXT);
    """)
    # --- safe migrations for databases created by older versions ---
    user_cols=[r[1] for r in conn.execute("PRAGMA table_info(users)")]
    if "recovery_code_hash" not in user_cols:
        conn.execute("ALTER TABLE users ADD COLUMN recovery_code_hash TEXT")
    att_sql_row=conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='attendance'").fetchone()
    att_cols=[r[1] for r in conn.execute("PRAGMA table_info(attendance)")]
    if att_sql_row and "UNIQUE(user_id,day,meal)" in att_sql_row[0].replace(" ",""):
        # Old schema keyed attendance by weekday only; rebuild keyed by date.
        conn.execute("ALTER TABLE attendance RENAME TO attendance_old")
        conn.execute("CREATE TABLE attendance(id INTEGER PRIMARY KEY,user_id INTEGER,"
                     "day TEXT,meal TEXT,date TEXT,UNIQUE(user_id,date,meal))")
        conn.execute("INSERT INTO attendance(id,user_id,day,meal,date) "
                     "SELECT id,user_id,day,meal,NULL FROM attendance_old")
        conn.execute("DROP TABLE attendance_old")
    elif "date" not in att_cols:
        conn.execute("ALTER TABLE attendance ADD COLUMN date TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_attendance_user_date_meal "
                     "ON attendance(user_id,date,meal)")
    timing_cols=[r[1] for r in conn.execute("PRAGMA table_info(meal_timings)")]
    if "day_type" not in timing_cols:
        # Old schema had one timing per meal. The real NGH timings differ
        # on working days vs holidays (Sat/Sun), so rebuild keyed by
        # day_type and seed both real timing sets. (Use reset-menu to
        # also replace an old menu; see README.)
        conn.execute("DROP TABLE meal_timings")
        conn.execute("CREATE TABLE meal_timings(day_type TEXT,meal TEXT,timing TEXT,"
                     "start_min INTEGER,end_min INTEGER,PRIMARY KEY(day_type,meal))")
        seed_timings(conn)
    # No default accounts are seeded. Manager/admin accounts are created
    # only from environment variables (or the create-manager CLI below).
    for id_var,pw_var,role,label in [
            ("UMESS_MANAGER_ID","UMESS_MANAGER_PASSWORD","manager","Mess Manager"),
            ("UMESS_ADMIN_ID","UMESS_ADMIN_PASSWORD","admin","Admin")]:
        sid=os.environ.get(id_var); pw=os.environ.get(pw_var)
        if sid and pw:
            existing=conn.execute("SELECT id FROM users WHERE student_id=?",(sid,)).fetchone()
            if existing:
                conn.execute("UPDATE users SET password_hash=?,role=? WHERE id=?",
                             (generate_password_hash(pw),role,existing[0]))
            else:
                conn.execute("INSERT INTO users(student_id,name,password_hash,role,created_at) "
                             "VALUES(?,?,?,?,?)",(sid,label,generate_password_hash(pw),role,now()))
    if conn.execute("SELECT COUNT(*) FROM meal_timings").fetchone()[0]==0:
        seed_timings(conn)
    if conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]==0:
        seed_menu_items(conn)
    if conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]==0:
        # Sample reviews belong to no login account (user_id NULL), so
        # there is no sample/default student password to discover.
        for k,(dish,meal,stars,hyg,text) in enumerate(SAMPLE_REVIEWS):
            ts=(datetime.now()-timedelta(days=k%5,hours=k)).isoformat(timespec="seconds")
            conn.execute("INSERT INTO reviews(user_id,dish,meal,stars,hygiene,text,created_at) VALUES(NULL,?,?,?,?,?,?)",
                         (dish,meal,stars,hyg,text,ts))
    conn.commit(); conn.close()

# ---------- helpers ----------
def err(msg,code=400): return jsonify({"error":msg}),code
def current_user():
    uid=session.get("user_id")
    if not uid: return None
    return db().execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
def login_required(f):
    @wraps(f)
    def w(*a,**k):
        if not current_user(): return err("Please login first.",401)
        return f(*a,**k)
    return w
def manager_required(f):
    @wraps(f)
    def w(*a,**k):
        u=current_user()
        if not u: return err("Please login first.",401)
        if u["role"] not in ("manager","admin"): return err("Mess management access only.",403)
        return f(*a,**k)
    return w
def log_activity(action):
    u=current_user(); actor=u["student_id"] if u else "system"
    db().execute("INSERT INTO activity_log(actor,action,created_at) VALUES(?,?,?)",(actor,action,now()))
def notify(user_id,text):
    if user_id: db().execute("INSERT INTO notifications(user_id,text,created_at) VALUES(?,?,?)",(user_id,text,now()))
def notify_students(text):
    for r in db().execute("SELECT id FROM users WHERE role='student'"): notify(r["id"],text)
def allergens(ingredients):
    t=(ingredients or "").lower(); out=[]
    if "peanut" in t: out.append("Peanut")
    if any(x in t for x in ["milk","butter","cream","curd","paneer","ghee"]): out.append("Milk / dairy")
    if any(x in t for x in ["wheat","maida","bread","noodles","breadcrumbs"]): out.append("Gluten")
    if "egg" in t: out.append("Egg")
    if "egg" not in t: out.append("Vegetarian")
    return out
def dish_dict(r):
    return {"id":r["id"],"day":r["day"],"meal":r["meal"],"name":r["name"],"ingredients":r["ingredients"],
            "masalas":r["masalas"],"available":bool(r["available"]),"allergens":allergens(r["ingredients"])}
def today(): return DAYS[datetime.now().weekday()]
def day_type_for(day):
    """NGH timings: Saturday & Sunday use the holiday timings."""
    return "holiday" if day in ("Sat","Sun") else "working"
def timings(day=None):
    """Meal timings for a day (default: today), by working/holiday type."""
    day_type=day_type_for(day or today())
    rows=db().execute("SELECT * FROM meal_timings WHERE day_type=?",(day_type,)).fetchall()
    found={r["meal"]:(r["timing"],r["start_min"],r["end_min"]) for r in rows}
    return {meal:found.get(meal,DEFAULT_TIMINGS[day_type][meal]) for meal in MEALS}
def all_timings():
    return {dt:{m:{"timing":t[0],"start_min":t[1],"end_min":t[2]}
                for m,t in timings("Sat" if dt=="holiday" else "Mon").items()}
            for dt in DAY_TYPES}
def now_serving():
    mins=datetime.now().hour*60+datetime.now().minute
    for meal,(t,s,e) in timings().items():
        if s<=mins<e: return meal
    return None
def next_meal():
    mins=datetime.now().hour*60+datetime.now().minute
    for meal in MEALS:
        if mins<timings()[meal][1]: return meal
    return "Breakfast"
def valid_stars(v):
    try: v=int(v)
    except Exception: return None
    return v if 1<=v<=5 else None
def body(): return request.get_json(silent=True) or request.form

# ---------- security helpers: CSRF, rate limiting, recovery codes ----------
def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"]=secrets.token_hex(32)
    return session["csrf_token"]

@app.before_request
def csrf_protect():
    """Every mutating /api/ request must carry the session CSRF token."""
    if request.path.startswith("/api/") and request.method in ("POST","PUT","DELETE","PATCH"):
        sent=request.headers.get("X-CSRF-Token","")
        expected=session.get("csrf_token","")
        if not expected or not secrets.compare_digest(sent,expected):
            return err("Missing or invalid CSRF token. Reload the page and try again.",403)

_rate_attempts=defaultdict(list)  # in-memory: resets on restart (see README)
def _rate_key(account):
    return (request.remote_addr or "unknown", request.path, (account or "").strip().lower())
def rate_limited(account):
    """True when this IP+account has too many recent failed attempts."""
    key=_rate_key(account); cutoff=time.time()-app.config["RATE_LIMIT_WINDOW"]
    _rate_attempts[key]=[t for t in _rate_attempts[key] if t>cutoff]
    return len(_rate_attempts[key])>=app.config["RATE_LIMIT_MAX"]
def record_auth_failure(account):
    _rate_attempts[_rate_key(account)].append(time.time())
def clear_auth_failures(account):
    _rate_attempts.pop(_rate_key(account),None)
def too_many():
    mins=max(1,round(app.config["RATE_LIMIT_WINDOW"]/60))
    return err(f"Too many failed attempts. Please wait about {mins} minute(s) and try again.",429)

def make_recovery_code():
    alphabet=string.ascii_uppercase+string.digits
    groups=["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3)]
    return "-".join(groups)
def set_recovery_code(conn_or_db,user_id):
    code=make_recovery_code()
    conn_or_db.execute("UPDATE users SET recovery_code_hash=? WHERE id=?",
                       (generate_password_hash(code),user_id))
    return code

def canonical_dish(name,meal=None):
    """Return the menu's exact dish name, or None if not on the menu.

    Matching is case-insensitive. When a meal is given, the dish must be
    served at that meal on at least one day.
    """
    name=(name or "").strip()
    if not name: return None
    if meal:
        row=db().execute("SELECT name FROM menu_items WHERE lower(name)=lower(?) AND meal=? LIMIT 1",
                         (name,meal)).fetchone()
    else:
        row=db().execute("SELECT name FROM menu_items WHERE lower(name)=lower(?) LIMIT 1",
                         (name,)).fetchone()
    return row["name"] if row else None

def backup_database(dest_dir=None,keep=10):
    """Back up SQLite DB with the sqlite3 backup API; keep newest `keep`."""
    dest_dir=dest_dir or app.config["BACKUP_DIR"]
    os.makedirs(dest_dir,exist_ok=True)
    stamp=datetime.now().strftime("%Y%m%d-%H%M%S")
    dest=os.path.join(dest_dir,f"umess-backup-{stamp}.db")
    n=1
    while os.path.exists(dest):
        dest=os.path.join(dest_dir,f"umess-backup-{stamp}-{n}.db"); n+=1
    src=sqlite3.connect(app.config["DB_PATH"])
    try:
        dst=sqlite3.connect(dest)
        try: src.backup(dst)
        finally: dst.close()
    finally: src.close()
    backups=sorted(f for f in os.listdir(dest_dir)
                   if f.startswith("umess-backup-") and f.endswith(".db"))
    for old in backups[:-keep] if keep and len(backups)>keep else []:
        os.remove(os.path.join(dest_dir,old))
    return dest

@app.route("/")
def home():
    csrf_token()
    return render_template("index.html")
@app.route("/api/csrf")
def api_csrf(): return jsonify({"csrf_token":csrf_token()})
@app.errorhandler(404)
def not_found(e): return err("Not found.",404)
@app.errorhandler(500)
def server_error(e): return err("Something went wrong on the server.",500)

# ---------- auth ----------
@app.route("/api/me")
def me():
    u=current_user()
    if not u: return jsonify({"user":None,"unread":0,"csrf_token":csrf_token()})
    unread=db().execute("SELECT COUNT(*) c FROM notifications WHERE user_id=? AND is_read=0",(u["id"],)).fetchone()["c"]
    return jsonify({"user":{"student_id":u["student_id"],"name":u["name"],"role":u["role"]},
                    "unread":unread,"csrf_token":csrf_token()})
@app.route("/api/register",methods=["POST"])
def register():
    d=body(); sid=(d.get("student_id") or "").strip(); name=(d.get("name") or "").strip(); pw=d.get("password") or ""
    if rate_limited(sid): return too_many()
    if not sid or not name:
        record_auth_failure(sid); return err("Enter your name and Student ID.")
    if len(pw)<6:
        record_auth_failure(sid); return err("Password must be at least 6 characters.")
    if db().execute("SELECT 1 FROM users WHERE student_id=?",(sid,)).fetchone():
        record_auth_failure(sid)
        return err("This Student ID is already registered. Please login.")
    cur=db().execute("INSERT INTO users(student_id,name,password_hash,role,created_at) VALUES(?,?,?,'student',?)",
                     (sid,name,generate_password_hash(pw),now()))
    code=set_recovery_code(db(),cur.lastrowid); db().commit()
    clear_auth_failures(sid)
    session["user_id"]=cur.lastrowid
    return jsonify({"ok":True,"message":"Registered and logged in.","recovery_code":code,
                    "recovery_note":"Save this recovery code somewhere safe. It is shown "
                                    "only once and is the only way to reset your password "
                                    "yourself. Only a hash of it is stored."})
@app.route("/api/login",methods=["POST"])
def login():
    d=body(); sid=(d.get("student_id") or d.get("username") or "").strip(); pw=d.get("password") or ""
    if rate_limited(sid): return too_many()
    u=db().execute("SELECT * FROM users WHERE student_id=?",(sid,)).fetchone()
    if not u or not check_password_hash(u["password_hash"],pw):
        record_auth_failure(sid)
        return err("Wrong Student ID / username or password.",401)
    clear_auth_failures(sid)
    session["user_id"]=u["id"]
    return jsonify({"ok":True,"role":u["role"],"name":u["name"]})
@app.route("/api/logout",methods=["POST"])
def logout():
    session.clear(); csrf_token()  # fresh CSRF token for the next login
    return jsonify({"ok":True,"csrf_token":session["csrf_token"]})
@app.route("/api/reset-password",methods=["POST"])
def reset_password():
    """Reset requires Student ID + recovery code + new password.

    A Student ID alone is never enough. On success the recovery code is
    rotated: the old code stops working and a new one is shown once.
    """
    d=body(); sid=(d.get("student_id") or "").strip(); pw=d.get("password") or ""
    code=(d.get("recovery_code") or "").strip().upper()
    if rate_limited(sid): return too_many()
    if len(pw)<6:
        record_auth_failure(sid); return err("New password must be at least 6 characters.")
    u=db().execute("SELECT * FROM users WHERE student_id=? AND role='student'",(sid,)).fetchone()
    if not u or not u["recovery_code_hash"] or not code or \
            not check_password_hash(u["recovery_code_hash"],code):
        record_auth_failure(sid)
        return err("Password reset failed. Check your Student ID and recovery code. "
                   "If you lost your code, ask mess management to issue a new one.",401)
    db().execute("UPDATE users SET password_hash=? WHERE id=?",(generate_password_hash(pw),u["id"]))
    new_code=set_recovery_code(db(),u["id"]); db().commit()
    clear_auth_failures(sid)
    return jsonify({"ok":True,"message":"Password reset. Please login with the new password. "
                                       "Save your new recovery code — it is shown only once.",
                    "recovery_code":new_code})
@app.route("/api/manager/reset-code",methods=["POST"])
@manager_required
def manager_reset_code():
    """Manager issues a one-time recovery code for a student who lost theirs."""
    sid=(body().get("student_id") or "").strip()
    u=db().execute("SELECT * FROM users WHERE student_id=? AND role='student'",(sid,)).fetchone()
    if not u: return err("No student account found for that Student ID.",404)
    code=set_recovery_code(db(),u["id"])
    log_activity(f"Issued a new password recovery code for student {sid}")
    notify(u["id"],"Mess management issued you a new password recovery code. "
                    "Ask them for it, then use Forgot password to set a new password.")
    db().commit()
    return jsonify({"ok":True,"student_id":sid,"recovery_code":code,
                    "message":"Give this code to the student in person. It replaces "
                              "their old code and is shown only once."})
@app.route("/api/manager/backup",methods=["POST"])
@manager_required
def manager_backup():
    try: path=backup_database()
    except Exception: return err("Backup failed. Check the server backup folder.",500)
    log_activity(f"Database backup created: {os.path.basename(path)}"); db().commit()
    return jsonify({"ok":True,"backup":os.path.basename(path),
                    "message":"Database backup created."})

# ---------- menu ----------
@app.route("/api/menu")
def api_menu():
    day=request.args.get("day",today())
    if day not in DAYS: day=today()
    q=(request.args.get("q") or "").strip().lower(); meal_f=request.args.get("meal","")
    menu={}
    for meal in MEALS:
        rows=db().execute("SELECT * FROM menu_items WHERE day=? AND meal=? ORDER BY id",(day,meal)).fetchall()
        dishes=[dish_dict(r) for r in rows if (not q or q in (r["name"]+" "+(r["ingredients"] or "")).lower())]
        if meal_f and meal!=meal_f: dishes=[]
        st=db().execute("SELECT * FROM meal_status WHERE day=? AND meal=?",(day,meal)).fetchone()
        menu[meal]={"timing":timings(day)[meal][0],"dishes":dishes,
                    "cancelled":bool(st and st["cancelled"]),"announcement":st["announcement"] if st else None}
    return jsonify({"day":day,"today":today(),"day_type":day_type_for(day),
                    "timing_label":DAY_TYPE_LABELS[day_type_for(day)],
                    "now_serving":now_serving(),"next_meal":next_meal(),
                    "menu_notes":MENU_NOTES,"ingredients_note":INGREDIENTS_NOTE,
                    "menu":menu})
@app.route("/api/schedule")
def schedule():
    out={}
    for day in DAYS:
        out[day]={}
        for meal in ("Lunch","Dinner"):
            rows=db().execute("SELECT name FROM menu_items WHERE day=? AND meal=? AND available=1",(day,meal)).fetchall()
            out[day][meal]=[r["name"] for r in rows]
    return jsonify({"schedule":out,"timings":all_timings(),
                    "timing_labels":DAY_TYPE_LABELS,"menu_notes":MENU_NOTES,
                    "ingredients_note":INGREDIENTS_NOTE})

@app.route("/api/manager/dishes",methods=["POST"])
@manager_required
def add_dish():
    d=body(); day=d.get("day"); meal=d.get("meal"); name=(d.get("name") or d.get("dish") or "").strip()
    if day not in DAYS or meal not in MEALS or not name: return err("Choose a valid day and meal and enter a dish name.")
    cur=db().execute("INSERT INTO menu_items(day,meal,name,ingredients,masalas) VALUES(?,?,?,?,?)",
                     (day,meal,name,d.get("ingredients",""),d.get("masalas","")))
    log_activity(f"Added dish {name} to {day} {meal}"); notify_students(f"Menu change: {name} added to {day} {meal}.")
    db().commit(); return jsonify({"ok":True,"id":cur.lastrowid})
@app.route("/api/manager/dishes/<int:item_id>",methods=["PUT","DELETE"])
@manager_required
def edit_dish(item_id):
    row=db().execute("SELECT * FROM menu_items WHERE id=?",(item_id,)).fetchone()
    if not row: return err("Dish not found.",404)
    if request.method=="DELETE":
        db().execute("DELETE FROM menu_items WHERE id=?",(item_id,))
        log_activity(f"Deleted dish {row['name']} from {row['day']} {row['meal']}")
        notify_students(f"Menu change: {row['name']} removed from {row['day']} {row['meal']}."); db().commit()
        return jsonify({"ok":True})
    d=body(); name=(d.get("name") or row["name"]).strip()
    if not name: return err("Dish name cannot be empty.")
    available=1 if str(d.get("available",row["available"])).lower() not in ("0","false","no") else 0
    db().execute("UPDATE menu_items SET name=?,ingredients=?,masalas=?,available=? WHERE id=?",
                 (name,d.get("ingredients",row["ingredients"]),d.get("masalas",row["masalas"]),available,item_id))
    log_activity(f"Edited dish {name} ({row['day']} {row['meal']}) available={available}")
    notify_students(f"Menu change: {name} updated in {row['day']} {row['meal']}."); db().commit()
    return jsonify({"ok":True})
@app.route("/api/manager/timings",methods=["POST"])
@manager_required
def set_timing():
    d=body(); meal=d.get("meal"); timing=(d.get("timing") or "").strip()
    day_type=d.get("day_type") or "working"
    if meal not in MEALS or not timing: return err("Choose a meal and enter its timing.")
    if day_type not in DAY_TYPES: return err("Choose working days or holidays/Sat-Sun.")
    try: s=int(d.get("start_min")); e=int(d.get("end_min"))
    except Exception:
        parsed=parse_timing_minutes(timing)
        if parsed: s,e=parsed
        else:
            ref="Sat" if day_type=="holiday" else "Mon"
            s,e=timings(ref)[meal][1],timings(ref)[meal][2]
    if e<=s: return err("Timing end must be after its start.")
    db().execute("INSERT INTO meal_timings(day_type,meal,timing,start_min,end_min) VALUES(?,?,?,?,?) "
                 "ON CONFLICT(day_type,meal) DO UPDATE SET timing=excluded.timing,"
                 "start_min=excluded.start_min,end_min=excluded.end_min",
                 (day_type,meal,timing,s,e))
    log_activity(f"Changed {meal} timing ({DAY_TYPE_LABELS[day_type]}) to {timing}")
    notify_students(f"Timing change ({DAY_TYPE_LABELS[day_type]}): {meal} is now {timing}.")
    db().commit(); return jsonify({"ok":True,"day_type":day_type})
@app.route("/api/manager/meal-status",methods=["POST"])
@manager_required
def meal_status():
    d=body(); day=d.get("day"); meal=d.get("meal")
    if day not in DAYS or meal not in MEALS: return err("Choose a valid day and meal.")
    cancelled=1 if str(d.get("cancelled","")).lower() in ("1","true","yes","on") else 0
    ann=(d.get("announcement") or "").strip()
    db().execute("INSERT INTO meal_status(day,meal,cancelled,announcement) VALUES(?,?,?,?) "
                 "ON CONFLICT(day,meal) DO UPDATE SET cancelled=excluded.cancelled,announcement=excluded.announcement",
                 (day,meal,cancelled,ann))
    log_activity(f"Meal status {day} {meal}: cancelled={cancelled} {ann}")
    notify_students(f"Announcement: {day} {meal} {'cancelled. ' if cancelled else ''}{ann}".strip())
    db().commit(); return jsonify({"ok":True})
@app.route("/api/manager/activity")
@manager_required
def activity():
    rows=db().execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 100").fetchall()
    return jsonify({"activity":[{"actor":r["actor"],"action":r["action"],"created_at":r["created_at"]} for r in rows]})

# ---------- reviews ----------
def review_dict(r):
    u=current_user()
    likes=db().execute("SELECT COUNT(*) c FROM agrees WHERE review_id=?",(r["id"],)).fetchone()["c"]
    agreed=bool(u and db().execute("SELECT 1 FROM agrees WHERE review_id=? AND user_id=?",(r["id"],u["id"])).fetchone())
    return {"id":r["id"],"dish":r["dish"],"meal":r["meal"],"stars":r["stars"],"hygiene":r["hygiene"],
            "text":r["text"],"created_at":r["created_at"],"likes":likes,"agreed":agreed,
            "author":"Anonymous student","mine":bool(u and u["id"]==r["user_id"]),
            "reported":bool(r["reported"]),"manager_response":r["manager_response"],"status":r["status"]}
@app.route("/api/reviews",methods=["GET","POST"])
def reviews():
    if request.method=="POST":
        u=current_user()
        if not u: return err("Please login as a student first.",401)
        if u["role"]!="student": return err("Only student accounts can post reviews.",403)
        d=body(); stars=valid_stars(d.get("stars")); hyg=valid_stars(d.get("hygiene") or stars)
        text=(d.get("text") or "").strip(); dish_name=(d.get("dish") or "").strip(); meal=d.get("meal") or "Lunch"
        if not dish_name or stars is None or not text: return err("Choose a dish, give 1–5 stars and write your review.")
        if meal not in MEALS: return err("Choose a valid meal.")
        dish_name=canonical_dish(dish_name,meal)
        if not dish_name:
            return err("That dish is not on the menu for that meal. "
                       "Please choose a dish from the menu.")
        cur=db().execute("INSERT INTO reviews(user_id,dish,meal,stars,hygiene,text,created_at) VALUES(?,?,?,?,?,?,?)",
                         (u["id"],dish_name,meal,stars,hyg,text,now())); db().commit()
        return jsonify({"ok":True,"id":cur.lastrowid})
    q="SELECT * FROM reviews WHERE hidden=0"; args=[]
    if request.args.get("meal"): q+=" AND meal=?"; args.append(request.args["meal"])
    if request.args.get("dish"): q+=" AND dish LIKE ?"; args.append("%"+request.args["dish"]+"%")
    if request.args.get("date"): q+=" AND date(created_at)=?"; args.append(request.args["date"])
    order={"newest":"id DESC","agreed":"(SELECT COUNT(*) FROM agrees WHERE review_id=reviews.id) DESC","lowest":"stars ASC"}.get(request.args.get("sort","newest"),"id DESC")
    rows=db().execute(q+f" ORDER BY {order}",args).fetchall()
    return jsonify({"reviews":[review_dict(r) for r in rows]})
@app.route("/api/reviews/<int:rid>/agree",methods=["POST"])
@login_required
def agree(rid):
    u=current_user(); r=db().execute("SELECT * FROM reviews WHERE id=? AND hidden=0",(rid,)).fetchone()
    if not r: return err("Review not found.",404)
    try:
        db().execute("INSERT INTO agrees(review_id,user_id) VALUES(?,?)",(rid,u["id"]))
    except sqlite3.IntegrityError:
        return err("You have already agreed with this review. One Agree per student.",409)
    notify(r["user_id"],f"Your review on {r['dish']} got an Agree from another student."); db().commit()
    likes=db().execute("SELECT COUNT(*) c FROM agrees WHERE review_id=?",(rid,)).fetchone()["c"]
    return jsonify({"ok":True,"likes":likes})
@app.route("/api/reviews/<int:rid>",methods=["PUT","DELETE"])
@login_required
def own_review(rid):
    u=current_user(); r=db().execute("SELECT * FROM reviews WHERE id=?",(rid,)).fetchone()
    if not r: return err("Review not found.",404)
    is_manager=u["role"] in ("manager","admin")
    if request.method=="DELETE":
        if r["user_id"]!=u["id"] and not is_manager: return err("You can only delete your own review.",403)
        if is_manager and r["user_id"]!=u["id"]: log_activity(f"Moderation: hid/deleted review #{rid} ({r['dish']})")
        db().execute("UPDATE reviews SET hidden=1 WHERE id=?",(rid,)); db().commit(); return jsonify({"ok":True})
    if r["user_id"]!=u["id"]: return err("You can only edit your own review.",403)
    d=body(); stars=valid_stars(d.get("stars") or r["stars"]); text=(d.get("text") or r["text"]).strip()
    if stars is None or not text: return err("Give 1–5 stars and write your review.")
    db().execute("UPDATE reviews SET stars=?,text=? WHERE id=?",(stars,text,rid)); db().commit()
    return jsonify({"ok":True})
@app.route("/api/reviews/<int:rid>/report",methods=["POST"])
@login_required
def report_review(rid):
    if not db().execute("SELECT 1 FROM reviews WHERE id=?",(rid,)).fetchone(): return err("Review not found.",404)
    db().execute("UPDATE reviews SET reported=1,status='reported' WHERE id=?",(rid,)); db().commit()
    return jsonify({"ok":True,"message":"Reported. Mess management will review it."})
@app.route("/api/reviews/<int:rid>/respond",methods=["POST"])
@manager_required
def respond_review(rid):
    r=db().execute("SELECT * FROM reviews WHERE id=?",(rid,)).fetchone()
    if not r: return err("Review not found.",404)
    text=(body().get("response") or "").strip()
    if not text: return err("Write a response first.")
    db().execute("UPDATE reviews SET manager_response=?,status='responded' WHERE id=?",(text,rid))
    log_activity(f"Responded to review #{rid} ({r['dish']})")
    notify(r["user_id"],f"Mess management responded to your review on {r['dish']}: {text}"); db().commit()
    return jsonify({"ok":True})
@app.route("/api/manager/reported-reviews")
@manager_required
def reported():
    rows=db().execute("SELECT * FROM reviews WHERE reported=1 AND hidden=0 ORDER BY id DESC").fetchall()
    return jsonify({"reviews":[review_dict(r) for r in rows]})

# ---------- leaderboard / analytics ----------
def board(since=None):
    q="SELECT dish,stars FROM reviews WHERE hidden=0"; args=[]
    if since: q+=" AND created_at>=?"; args.append(since)
    totals=defaultdict(lambda:[0,0])
    for r in db().execute(q,args): totals[r["dish"]][0]+=r["stars"]; totals[r["dish"]][1]+=1
    out=[{"dish":d,"rating":round(s/c,2),"count":c} for d,(s,c) in totals.items()]
    return sorted(out,key=lambda x:(-x["rating"],-x["count"]))
@app.route("/api/leaderboard")
def leaderboard():
    weekly=board((datetime.now()-timedelta(days=7)).isoformat(timespec="seconds"))
    allb=board(); flagged=[x for x in allb if x["rating"]<=2.5 and x["count"]>=2]
    return jsonify({"leaderboard":allb,"weekly":weekly,"lowest":allb[-1] if allb else None,"flagged":flagged})
@app.route("/api/manager/analytics")
@manager_required
def analytics():
    b=board()
    avg=db().execute("SELECT AVG(stars) a,COUNT(*) c FROM reviews WHERE hidden=0").fetchone()
    comp=db().execute("SELECT status,COUNT(*) c FROM complaints GROUP BY status").fetchall()
    att=db().execute("SELECT date,day,meal,COUNT(*) c FROM attendance WHERE date IS NOT NULL GROUP BY date,day,meal ORDER BY date,meal").fetchall()
    waste=db().execute("SELECT kind,COUNT(*) c FROM waste_reports GROUP BY kind").fetchall()
    return jsonify({"avg_rating":round(avg["a"],2) if avg["a"] else None,"review_count":avg["c"],
      "popular":b[0] if b else None,"lowest":b[-1] if b else None,
      "complaints":{r["status"]:r["c"] for r in comp},
      "attendance":[{"date":r["date"],"day":r["day"],"meal":r["meal"],"count":r["c"]} for r in att],
      "waste":{r["kind"]:r["c"] for r in waste}})

# ---------- notifications ----------
@app.route("/api/notifications")
@login_required
def notifications():
    u=current_user(); rows=db().execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100",(u["id"],)).fetchall()
    return jsonify({"notifications":[{"id":r["id"],"text":r["text"],"is_read":bool(r["is_read"]),"created_at":r["created_at"]} for r in rows],
                    "unread":sum(1 for r in rows if not r["is_read"])})
@app.route("/api/notifications/read",methods=["POST"])
@login_required
def notifications_read():
    u=current_user(); d=body()
    if d.get("id"): db().execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?",(d["id"],u["id"]))
    else: db().execute("UPDATE notifications SET is_read=1 WHERE user_id=?",(u["id"],))
    db().commit(); return jsonify({"ok":True})

# ---------- complaints, waste, attendance, suggestions ----------
@app.route("/api/complaints",methods=["GET","POST"])
@login_required
def complaints():
    u=current_user()
    if request.method=="POST":
        d=body(); cat=d.get("category"); text=(d.get("text") or "").strip()
        if cat not in ("undercooked","taste","hygiene","other") or not text:
            return err("Choose a complaint category and describe the problem.")
        dish_name=(d.get("dish") or "").strip()
        if dish_name:
            dish_name=canonical_dish(dish_name)
            if not dish_name:
                return err("That dish is not on the menu. Please enter a dish "
                           "from the menu, or leave the dish blank.")
        cur=db().execute("INSERT INTO complaints(user_id,category,dish,text,created_at) VALUES(?,?,?,?,?)",
                         (u["id"],cat,dish_name,text,now())); db().commit()
        return jsonify({"ok":True,"id":cur.lastrowid,"status":"open"})
    if u["role"] in ("manager","admin"):
        rows=db().execute("SELECT * FROM complaints ORDER BY id DESC").fetchall()
    else:
        rows=db().execute("SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC",(u["id"],)).fetchall()
    return jsonify({"complaints":[{"id":r["id"],"category":r["category"],"dish":r["dish"],"text":r["text"],
                                     "status":r["status"],"created_at":r["created_at"]} for r in rows]})
@app.route("/api/complaints/<int:cid>/status",methods=["POST"])
@manager_required
def complaint_status(cid):
    status=body().get("status")
    if status not in ("open","in-progress","resolved"): return err("Status must be open, in-progress or resolved.")
    r=db().execute("SELECT * FROM complaints WHERE id=?",(cid,)).fetchone()
    if not r: return err("Complaint not found.",404)
    db().execute("UPDATE complaints SET status=? WHERE id=?",(status,cid))
    log_activity(f"Complaint #{cid} status -> {status}")
    notify(r["user_id"],f"Your {r['category']} complaint is now {status}."); db().commit()
    return jsonify({"ok":True})
@app.route("/api/waste",methods=["POST"])
@login_required
def waste():
    d=body()
    if d.get("kind") not in ("leftover","shortage"): return err("Choose leftover or shortage.")
    db().execute("INSERT INTO waste_reports(user_id,kind,meal,details,created_at) VALUES(?,?,?,?,?)",
                 (current_user()["id"],d["kind"],d.get("meal",""),d.get("details",""),now())); db().commit()
    return jsonify({"ok":True,"message":"Thank you — reported to mess management."})
@app.route("/api/attendance",methods=["GET","POST"])
def attendance():
    if request.method=="POST":
        u=current_user()
        if not u: return err("Please login first.",401)
        d=body(); meal=d.get("meal")
        if meal not in MEALS: return err("Choose a valid meal.")
        raw=(d.get("date") or d.get("attendance_date") or "").strip()
        if raw:
            try: chosen=datetime.strptime(raw,"%Y-%m-%d").date()
            except ValueError: return err("Enter the date as YYYY-MM-DD.")
        else:
            chosen=date.today()
        if chosen<date.today(): return err("Attendance date cannot be in the past.")
        if chosen>date.today()+timedelta(days=7):
            return err("Attendance can only be marked up to 7 days ahead.")
        day=DAYS[chosen.weekday()]
        try:
            db().execute("INSERT INTO attendance(user_id,day,meal,date) VALUES(?,?,?,?)",
                         (u["id"],day,meal,chosen.isoformat()))
        except sqlite3.IntegrityError:
            return err("You have already marked attendance for this meal on that date.",409)
        db().commit()
        return jsonify({"ok":True,"date":chosen.isoformat(),"day":day,"meal":meal})
    rows=db().execute("SELECT date,day,meal,COUNT(*) c FROM attendance "
                      "WHERE date IS NOT NULL GROUP BY date,day,meal ORDER BY date,meal").fetchall()
    return jsonify({"attendance":[{"date":r["date"],"day":r["day"],"meal":r["meal"],
                                    "count":r["c"]} for r in rows]})
@app.route("/api/suggestions",methods=["GET","POST"])
def suggestions():
    if request.method=="POST":
        u=current_user()
        if not u: return err("Please login first.",401)
        d=body(); dish_name=(d.get("dish") or "").strip()
        if not dish_name: return err("Enter the dish you suggest.")
        cur=db().execute("INSERT INTO suggestions(user_id,dish,reason,created_at) VALUES(?,?,?,?)",
                         (u["id"],dish_name,d.get("reason",""),now())); db().commit()
        return jsonify({"ok":True,"id":cur.lastrowid})
    rows=db().execute("SELECT s.*,(SELECT COUNT(*) FROM suggestion_votes v WHERE v.suggestion_id=s.id) votes "
                       "FROM suggestions s ORDER BY votes DESC,s.id DESC").fetchall()
    return jsonify({"suggestions":[{"id":r["id"],"dish":r["dish"],"reason":r["reason"],"votes":r["votes"]} for r in rows]})
@app.route("/api/suggestions/<int:sid>/vote",methods=["POST"])
@login_required
def vote(sid):
    try: db().execute("INSERT INTO suggestion_votes(suggestion_id,user_id) VALUES(?,?)",(sid,current_user()["id"]))
    except sqlite3.IntegrityError: return err("You have already voted for this suggestion.",409)
    db().commit(); return jsonify({"ok":True})
@app.route("/api/profile")
@login_required
def profile():
    u=current_user()
    revs=db().execute("SELECT * FROM reviews WHERE user_id=? AND hidden=0 ORDER BY id DESC",(u["id"],)).fetchall()
    comps=db().execute("SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC",(u["id"],)).fetchall()
    return jsonify({"user":{"student_id":u["student_id"],"name":u["name"],"role":u["role"]},
      "my_reviews":[review_dict(r) for r in revs],
      "my_complaints":[{"id":r["id"],"category":r["category"],"dish":r["dish"],"text":r["text"],"status":r["status"]} for r in comps]})

def parse_timing_minutes(text):
    """Parse '07:30 AM to 10:00 AM' style text into (start_min,end_min)."""
    import re
    found=re.findall(r"(\d{1,2}):(\d{2})\s*([AaPp][Mm])",text or "")
    if len(found)<2: return None
    def mins(h,m,ap):
        h=int(h)%12+(12 if ap.lower()=="pm" else 0)
        return h*60+int(m)
    return mins(*found[0]),mins(*found[1])

def reset_menu(path=None):
    """Replace menu + timings with the real menu/timings in an existing DB.

    Users (including the manager account), reviews, complaints and
    notifications are preserved. Only menu_items and meal_timings change.
    """
    init_db(path)
    conn=sqlite3.connect(path or app.config["DB_PATH"])
    conn.execute("DELETE FROM menu_items")
    conn.execute("DELETE FROM meal_timings")
    seed_menu_items(conn); seed_timings(conn)
    conn.execute("INSERT INTO activity_log(actor,action,created_at) VALUES('system',?,?)",
                 ("Menu reset to the real Chitkara/NGH menu and timings",now()))
    conn.commit(); conn.close()

def create_manager_cli(role="manager"):
    """Create/update a manager or admin account. No default password:
    the password comes from the environment or an interactive prompt."""
    prefix="UMESS_ADMIN" if role=="admin" else "UMESS_MANAGER"
    sid=os.environ.get(prefix+"_ID") or input(f"{role} username / ID: ").strip()
    # Only prompt for a display name interactively; env-driven creation
    # (scripts/deployment) must never block waiting for input.
    name=os.environ.get(prefix+"_NAME") or (
        input("Display name: ").strip() if sys.stdin.isatty() else "") or sid
    pw=os.environ.get(prefix+"_PASSWORD") or getpass.getpass("Password (min 8 characters): ")
    if not sid: print("No username given."); return 1
    if len(pw)<8: print("Password must be at least 8 characters."); return 1
    init_db()
    conn=sqlite3.connect(app.config["DB_PATH"])
    existing=conn.execute("SELECT id FROM users WHERE student_id=?",(sid,)).fetchone()
    if existing:
        conn.execute("UPDATE users SET name=?,password_hash=?,role=? WHERE id=?",
                     (name,generate_password_hash(pw),role,existing[0]))
        action="updated"
    else:
        conn.execute("INSERT INTO users(student_id,name,password_hash,role,created_at) "
                     "VALUES(?,?,?,?,?)",(sid,name,generate_password_hash(pw),role,now()))
        action="created"
    conn.commit(); conn.close()
    print(f"{role} account '{sid}' {action}. Login on the page with that username.")
    return 0

if __name__=="__main__":
    args=sys.argv[1:]
    if args and args[0]=="create-manager":
        raise SystemExit(create_manager_cli("admin" if len(args)>1 and args[1]=="admin" else "manager"))
    if args and args[0]=="reset-menu":
        reset_menu()
        print("Menu and timings replaced with the real Chitkara/NGH menu. "
              "Accounts, reviews, complaints and notifications were kept.")
        raise SystemExit(0)
    if args and args[0]=="backup":
        init_db(); print("Backup created:",backup_database()); raise SystemExit(0)
    init_db()
    host=os.environ.get("UMESS_HOST","127.0.0.1")
    port=int(os.environ.get("UMESS_PORT","5000"))
    debug=os.environ.get("UMESS_DEBUG")=="1"  # debug OFF by default
    print(f"UMess running at http://{host}:{port} (debug={'on' if debug else 'off'})")
    app.run(host=host,port=port,debug=debug)
