# StayFinder

## Live Website
https://stayfinder-2gq6.onrender.com

## 📖 About the Project
StayFinder is an Airbnb-style booking website where guests can explore and book stays, and hosts can list their properties. Host access is controlled through admin approval.

## Features
- Guest and host roles
- Property listings
- Property bookings
- Reviews
- Admin approval for hosts

## Technologies Used
- **Backend:** Python (Flask)
- **Database:** MySQL (local), TiDB Cloud (live)
- **Frontend:** HTML, CSS
- **Deployment:** Render

## Project Structure
```
stayfinder/
├── static/
│   ├── css/
│   │   └── style.css
│   └── images/
│       └── logo.svg
├── templates/
│   ├── admin.html
│   ├── base.html
│   ├── bookings.html
│   ├── dashboard.html
│   ├── home.html
│   ├── listing_form.html
│   ├── listing.html
│   ├── login.html
│   └── signup.html
├── .gitignore
├── app.py
├── db.py
├── README.md
├── requirements.txt
└── schema.sql
```

## Installation
1. Clone the repository
   ```bash
   git clone https://github.com/Shubhampal987/stayfinder.git
   cd stayfinder
   ```
2. Install dependencies
   ```bash
   pip install -r requirements.txt
   ```
3. Create a MySQL database named `stayfinder` and add the `users`, `listings`, `bookings` and `reviews` tables.
4. Create a `.env` file
   ```
   DB_PASSWORD=your_mysql_password
   ```
   5. Run the app
   ```bash
   python app.py
   ```
6. Open `http://127.0.0.1:5000`
## Developed By
**Shubham Pal**
