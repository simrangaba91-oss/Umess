UMess — Your Smart Mess Companion (fully working Python version)
================================================================
Chitkara University, Punjab — NGH Hostel Mess (real weekly menu and timings)

HOW TO RUN
----------
1. Open Terminal in this UMess folder.
2. pip3 install -r requirements.txt
3. Create the first mess-management account (see ACCOUNTS below).
4. python3 app.py
5. Open http://127.0.0.1:5000 in your browser.
   Keep Terminal open while using the website. Press Ctrl+C to stop.

PROJECT STRUCTURE
-----------------
UMess/
  app.py                  Python backend (Flask + SQLite)
  backup_db.py            Database backup script
  templates/index.html    Page structure
  static/css/style.css    Design (black top bar, red accent, white cards)
  static/js/script.js     Front-end behaviour (fetches data from Python API)
  static/images/          Food photos (thali, paneer, paratha)
  tests/test_app.py       Automated tests
  requirements.txt
  umess.db                SQLite database, created automatically on first run
  backups/                Timestamped database backups (created on backup)

HOW STORAGE WORKS (correct description)
---------------------------------------
Reviews, menu changes, accounts, notifications, complaints and votes are
saved in the SQLite database (umess.db) by the Python backend. They are
NOT saved only in the browser, so they stay after refresh/restart and are
shared between students and mess management. (The old HTML-only version
kept everything in JavaScript variables, so it disappeared on refresh.)

ACCOUNTS — NO DEFAULT PASSWORDS
-------------------------------
There are NO default manager, admin or sample-student accounts, and no
known passwords anywhere in the code, page or this README. Sample reviews
belong to no login account.

Create the first mess-management account in ONE of these ways:

  Option A — command line (asks for username and password):
      python3 app.py create-manager
      python3 app.py create-manager admin      (for an admin account)

  Option B — environment variables (created/updated on startup):
      UMESS_MANAGER_ID=<username> UMESS_MANAGER_PASSWORD=<strong password> python3 app.py
      UMESS_ADMIN_ID=<username>   UMESS_ADMIN_PASSWORD=<strong password>   python3 app.py

Use a strong password of at least 8 characters. Do not share it or write
it into the code.

Students: register on the page with name + Student ID + password, then
login. Reviews always show only as "Anonymous student".
Passwords are stored hashed (werkzeug), never in plain text, and no
credentials are written in the HTML or JavaScript.

PASSWORD RESET — RECOVERY CODE
------------------------------
When a student registers, the page shows a recovery code ONCE
(e.g. ABCD-2345-EFGH). The student must save it somewhere safe. Only a
hash of the code is stored in the database.

Forgot password requires Student ID + recovery code + new password.
A Student ID alone can never reset a password. After a successful reset
the old code stops working and a new recovery code is shown once.

If a student loses their code, mess management can issue a new one from
the Mess Management panel ("Issue a password recovery code") and give it
to the student in person. Issuing a code replaces the old one.
(No email is sent; a real deployment could add email verification too.)

SECURITY SETTINGS
-----------------
Secret key: set UMESS_SECRET before deployment. There is no hardcoded
fallback secret. Generate one with:
    python3 -c "import secrets; print(secrets.token_hex(32))"
then run, for example:
    UMESS_SECRET=<paste the generated value> python3 app.py
If UMESS_SECRET is not set, the app prints a warning and uses a random
secret for that run only, so everyone is logged out when it restarts.
Session cookies are HttpOnly and SameSite=Lax; set UMESS_COOKIE_SECURE=1
when serving over HTTPS so cookies are Secure as well.

Debug mode is OFF by default. Only UMESS_DEBUG=1 turns it on (local
development only — never for deployment).
Host/port: UMESS_HOST (default 127.0.0.1) and UMESS_PORT (default 5000).

CSRF protection: every form/API action that changes data requires a
CSRF token tied to your session; the page sends it automatically and
the server rejects requests without it.

Login rate limiting: after 5 failed login / registration / password
reset attempts for the same account from the same address within
5 minutes, further attempts are refused for a while (HTTP 429).
Limits can be changed with UMESS_RATE_LIMIT_MAX and
UMESS_RATE_LIMIT_WINDOW (seconds). The counters are kept in memory, so
they reset when the server restarts.

DATABASE BACKUP AND RESTORE
---------------------------
Back up in any of these ways:
  - Mess Management panel on the page: "Back Up Database Now"
  - Terminal:  python3 backup_db.py
  - Terminal:  python3 app.py backup
Each backup is a timestamped file in backups/ (for example
backups/umess-backup-20261212-203000.db), made with the SQLite backup
API. Only the newest 10 backups are kept.

Restore: stop the server, copy the backup file you want over umess.db
(keep a copy of the current umess.db first, just in case), then start
the server again:
    cp backups/umess-backup-YYYYMMDD-HHMMSS.db umess.db
    python3 app.py

WHAT WORKS
----------
- Student registration, login (password checked), logout, persistent
  session, recovery-code password reset (see above)
- Manager/admin login checked on the server for every management action,
  with an activity log of who changed what and when
- Real Chitkara menu in the database (Mon-Sun, 4 meals, working-day and
  holiday/Sat-Sun timings, basic indicative ingredients, allergy/dietary
  labels). Manager can add/edit/delete dishes, mark a dish unavailable,
  change meal timings per day-type, cancel a meal / publish announcements.
  Changes persist and notify students.
- Reviews in the database with date/time, hygiene rating, one Agree per
  student, report, manager response, edit/delete own review, filters by
  meal/date, moderation of reported reviews. Review and complaint dish
  names are validated against the menu (unknown dishes are rejected;
  dish suggestions are exempt, since they propose new dishes).
- Dynamic leaderboard calculated from reviews (average = total stars /
  number of ratings), with rating counts, lowest-rated and weekly board
- Notifications per user with read/unread, unread badge, history;
  generated on menu changes, Agrees and manager responses; the page checks
  for new notifications every 30 seconds
- Food-quality complaints with open / in-progress / resolved status
- Food waste / shortage reporting
- "I plan to eat" attendance by actual calendar date (today up to 7 days
  ahead; past dates rejected), with counts by date and meal
- Dish suggestions with one vote per student
- Manager analytics dashboard, FAQ, contact and privacy sections, footer
- Profile / feedback history for logged-in students
- Mobile responsive, keyboard focus indicators, aria labels, aria-selected
  day tabs, role=alert errors, status shown in words not colour alone
- CSRF protection, login rate limiting, secure secret key handling,
  debug off by default, database backup (see SECURITY SETTINGS above)

TESTS
-----
  python3 tests/test_app.py
covers student registration/login, recovery-code reset (including that a
Student ID alone cannot reset), no default manager account, CSRF
rejection, login rate limiting, dish-name validation, attendance date
validation, manager menu editing/deletion, reviews/ratings/notifications,
complaints, suggestions, database backup, real menu/timings seeding
(working vs holiday timings) and reset-menu preserving accounts.
(If pytest is installed, python3 -m pytest tests/ -q also works.)

REAL MENU AND TIMINGS
---------------------
The menu is the real Chitkara University weekly mess menu (Mon-Sun,
Breakfast/Lunch/Snacks/Dinner), seeded into the database on first run.
Items with "/" are alternatives served as per availability on the
alternative week. Menu notes from the board (subject to change, sick
meal kit, seasonal vegetables, standard paneer/milk portion) are shown
under the menu on the page.

NGH Hostel Mess timings:
  All working days:
    Breakfast 07:30 AM to 10:00 AM   Lunch  12:00 PM to 02:30 PM
    Snacks    03:45 PM to 05:00 PM   Dinner 07:30 PM to 10:15 PM
  On holidays, including Saturday & Sunday:
    Breakfast 08:00 AM to 09:30 AM   Lunch  12:30 PM to 02:30 PM
    Snacks    05:00 PM to 05:30 PM   Dinner 07:30 PM to 09:00 PM
The menu page shows the correct timings for the selected day
(Sat/Sun = holiday timings), "Now serving" uses today's timings, and
the Schedule section lists both timing sets. Mess management can edit
timings per day-type (working days, or holidays/Sat-Sun) in the
management panel.

Ingredients: the mess board does not list ingredients, so each dish
shows short basic/indicative ingredients worked out from the dish name
(so allergy labels for peanut, milk/dairy, gluten and egg still work).
They are not the mess's exact recipe.

EXISTING INSTALLS — GET THE REAL MENU WITHOUT LOSING ACCOUNTS
-------------------------------------------------------------
If you already ran an older version, your umess.db still has the old
menu, because seeding only happens on a fresh database. Stop the
server, back up first (python3 app.py backup), then run:

    python3 app.py reset-menu
    python3 app.py

reset-menu replaces only the menu dishes and meal timings with the
real menu/timings above. Your manager account, student accounts,
reviews, complaints and notifications are kept. Do NOT delete
umess.db unless you want to lose those accounts and reviews.
