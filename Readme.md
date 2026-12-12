# UMess — Your Smart Mess Companion

UMess is a Python Flask and SQLite web application for the Chitkara University hostel mess. It shows the real weekly mess menu and NGH Hostel mess timings, and allows students to review dishes anonymously.

**Student1:**  Simran Gaba 
**Student2:**  Piya Goyal 
**Roll Number of student 1:**  2610994024 
**Roll Number of student 2:**  2610994022
**University:** Chitkara University, Punjab

## Features

- Real weekly mess menu, Monday to Sunday — breakfast, lunch, snacks and dinner
- NGH Hostel mess timings for working days and for holidays including Saturday and Sunday
- Student registration and login with hashed passwords
- Anonymous student reviews — reviews show only as "Anonymous student"
- Star ratings and hygiene ratings
- One Agree per student on each review
- Dish Leaderboard calculated from real student ratings
- Notifications for menu changes, Agrees and management responses
- Food-quality complaints with open, in-progress and resolved status
- Food waste and shortage reporting
- Meal attendance — "I plan to eat"
- Dish suggestions and voting
- Allergy and dietary labels
- Mess Management login to add, edit and delete dishes, change timings, mark dishes unavailable, cancel meals, respond to reviews and view analytics
- Password reset using a recovery code given at registration
- CSRF protection and login rate limiting
- Database backup

## Technologies Used

- Python
- Flask
- SQLite
- HTML
- CSS
- JavaScript
- SQL

## Project Structure

```text
UMess/
├── app.py
├── backup_db.py
├── requirements.txt
├── README.md
├── templates/
│   └── index.html
├── static/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   └── script.js
│   └── images/
├── tests/
│   └── test_app.py
└── umess.db        (created automatically, not uploaded to GitHub)
```

## How to Run

Install Flask:

```bash
pip3 install flask
```

Create the first Mess Management account:

```bash
python3 app.py create-manager
```

Set a secret key:

```bash
export UMESS_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
```

Run the website:

```bash
python3 app.py
```

Then open in your browser:

```text
http://127.0.0.1:5000
```

Students register first with their Student ID and must save the recovery code shown at registration. It is needed if they forget their password.

## Mess Timings

### All Working Days

| Meal | Timing |
|---|---|
| Breakfast | 07:30 AM to 10:00 AM |
| Lunch | 12:00 PM to 02:30 PM |
| Snacks | 03:45 PM to 05:00 PM |
| Dinner | 07:30 PM to 10:15 PM |

### On Holidays, Including Saturday and Sunday

| Meal | Timing |
|---|---|
| Breakfast | 08:00 AM to 09:30 AM |
| Lunch | 12:30 PM to 02:30 PM |
| Snacks | 05:00 PM to 05:30 PM |
| Dinner | 07:30 PM to 09:00 PM |

## Database Backup

```bash
python3 app.py backup
```

Backups are saved in the `backups/` folder. The latest 10 backups are kept.

## Update the Menu

To replace the menu in an existing database with the real mess menu, without losing accounts:

```bash
python3 app.py backup
python3 app.py reset-menu
python3 app.py
```

## Run Tests

```bash
python3 tests/test_app.py
```

## Security Notes

- Passwords are stored hashed, never as plain text.
- There is no default manager password. The manager account is created with `python3 app.py create-manager`.
- The secret key comes from the `UMESS_SECRET` environment variable.
- Flask debug mode is off by default.
- The database file `umess.db` is ignored by Git and is not uploaded to GitHub.