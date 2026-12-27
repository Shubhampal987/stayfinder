import os
import secrets
from datetime import date
from functools import wraps

import mysql.connector
from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_connection

app = Flask(__name__)
# db.py has already loaded .env
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    if request.method == "POST":
        token = session.get("csrf_token")
        if not token or token != request.form.get("csrf_token"):
            abort(400)


@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "")
    max_price = request.args.get("max_price", "").strip()

    sql = "SELECT * FROM listings WHERE 1=1"
    params = []
    if q:
        sql += " AND (location LIKE %s OR title LIKE %s)"
        params += [f"%{q}%", f"%{q}%"]
    if category in CATEGORIES:
        sql += " AND category = %s"
        params.append(category)
    if max_price.isdecimal():
        sql += " AND price <= %s"
        params.append(int(max_price))
    sql += " ORDER BY id DESC"

    listings = run_query(sql, tuple(params), fetch=True)
    return render_template("home.html", listings=listings, categories=CATEGORIES,
                           q=q, category=category, max_price=max_price)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role ="guest"

        if not name or not email or len(password) < 8 or role not in ("guest", "host"):
            flash("Fill all fields. Password needs at least 8 characters.")
            return redirect(url_for("signup"))

        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (%s, %s, %s, %s)",
                (name, email, generate_password_hash(password), role),
            )
            conn.commit()
        except mysql.connector.IntegrityError:
            flash("This email is already registered.")
            return redirect(url_for("signup"))
        finally:
            cursor.close()
            conn.close()

        flash("Account created. Please log in.")
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            session["role"] = user["role"]
            session["is_admin"] = bool(user["is_admin"])
            return redirect(url_for("home"))

        flash("Wrong email or password.")
        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("home"))


CATEGORIES = ("beach", "nature", "city")


def run_query(sql, params=(), fetch=False):
    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, params)
    rows = cursor.fetchall() if fetch else None
    conn.commit()
    cursor.close()
    conn.close()
    return rows


def host_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        if session.get("role") != "host":
            abort(403)
        rows = run_query("SELECT is_approved FROM users WHERE id = %s",
                         (session["user_id"],), fetch=True)
        if not rows or not rows[0]["is_approved"]:
            flash("Your host account is waiting for admin approval.")
            return redirect(url_for("home"))
        return view(*args, **kwargs)

    return wrapper


def read_listing_form():
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    location = request.form.get("location", "").strip()
    category = request.form.get("category", "")
    image = request.form.get("image", "").strip()
    try:
        price = float(request.form.get("price", ""))
    except ValueError:
        return None
    if not title or not location or category not in CATEGORIES or not 0 < price < 1000000:
        return None
    return (title, description, location, category, price, image)


@app.route("/dashboard")
@host_only
def dashboard():
    listings = run_query(
        "SELECT * FROM listings WHERE host_id = %s ORDER BY id DESC",
        (session["user_id"],), fetch=True)
    return render_template("dashboard.html", listings=listings)


@app.route("/listings/new", methods=["GET", "POST"])
@host_only
def new_listing():
    if request.method == "POST":
        data = read_listing_form()
        if not data:
            flash("Check the title, location, category and price.")
            return redirect(url_for("new_listing"))
        run_query(
            "INSERT INTO listings (title, description, location, category, price, image, host_id)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            data + (session["user_id"],))
        flash("Listing added.")
        return redirect(url_for("dashboard"))
    return render_template("listing_form.html", listing={}, categories=CATEGORIES)


@app.route("/listings/<int:listing_id>/edit", methods=["GET", "POST"])
@host_only
def edit_listing(listing_id):
    rows = run_query(
        "SELECT * FROM listings WHERE id = %s AND host_id = %s",
        (listing_id, session["user_id"]), fetch=True)
    if not rows:
        abort(404)
    if request.method == "POST":
        data = read_listing_form()
        if not data:
            flash("Check the title, location, category and price.")
            return redirect(url_for("edit_listing", listing_id=listing_id))
        run_query(
            "UPDATE listings SET title=%s, description=%s, location=%s, category=%s,"
            " price=%s, image=%s WHERE id=%s AND host_id=%s",
            data + (listing_id, session["user_id"]))
        flash("Listing updated.")
        return redirect(url_for("dashboard"))
    return render_template("listing_form.html", listing=rows[0], categories=CATEGORIES)


@app.route("/listings/<int:listing_id>/delete", methods=["POST"])
@host_only
def delete_listing(listing_id):
    run_query("DELETE FROM listings WHERE id = %s AND host_id = %s",
              (listing_id, session["user_id"]))
    flash("Listing deleted.")
    return redirect(url_for("dashboard"))


@app.route("/listings/<int:listing_id>")
def listing_detail(listing_id):
    rows = run_query("SELECT * FROM listings WHERE id = %s", (listing_id,), fetch=True)
    if not rows:
        abort(404)
    reviews = run_query(
        "SELECT r.rating, r.comment, u.name FROM reviews r"
        " JOIN bookings b ON b.id = r.booking_id"
        " JOIN users u ON u.id = b.guest_id"
        " WHERE b.listing_id = %s ORDER BY r.id DESC",
        (listing_id,), fetch=True)
    average = round(sum(r["rating"] for r in reviews) / len(reviews), 1) if reviews else None
    return render_template("listing.html", listing=rows[0], today=date.today().isoformat(),
                           reviews=reviews, average=average)


@app.route("/listings/<int:listing_id>/book", methods=["POST"])
def book(listing_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("role") != "guest":
        abort(403)
    back = redirect(url_for("listing_detail", listing_id=listing_id))
    try:
        check_in = date.fromisoformat(request.form.get("check_in", ""))
        check_out = date.fromisoformat(request.form.get("check_out", ""))
        guests = int(request.form.get("guests", ""))
    except ValueError:
        flash("Enter valid dates and guests.")
        return back
    nights = (check_out - check_in).days
    if check_in < date.today() or not 1 <= nights <= 30 or not 1 <= guests <= 10:
        flash("Choose future dates (1 to 30 nights) and 1 to 10 guests.")
        return back

    conn = get_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        # Lock the listing so two people cannot book the same dates together
        cursor.execute("SELECT price FROM listings WHERE id = %s FOR UPDATE", (listing_id,))
        listing = cursor.fetchone()
        if not listing:
            abort(404)
        cursor.execute(
            "SELECT id FROM bookings WHERE listing_id = %s AND status = 'confirmed'"
            " AND check_in < %s AND check_out > %s FOR UPDATE",
            (listing_id, check_out, check_in))
        if cursor.fetchall():
            flash("These dates are already booked.")
            return back
        total = listing["price"] * nights
        cursor.execute(
            "INSERT INTO bookings (listing_id, guest_id, check_in, check_out, guests, total_price)"
            " VALUES (%s, %s, %s, %s, %s, %s)",
            (listing_id, session["user_id"], check_in, check_out, guests, total))
        conn.commit()
    finally:
        cursor.close()
        conn.close()
    flash(f"Booking confirmed. Total: ₹{total}")
    return redirect(url_for("my_bookings"))


@app.route("/bookings")
def my_bookings():
    if "user_id" not in session:
        return redirect(url_for("login"))
    # Guests see their trips, hosts see bookings on their listings
    column = "l.host_id" if session.get("role") == "host" else "b.guest_id"
    bookings = run_query(
        "SELECT b.*, l.title, u.name AS guest_name, r.rating FROM bookings b"
        " LEFT JOIN reviews r ON r.booking_id = b.id"
        " JOIN listings l ON l.id = b.listing_id"
        " JOIN users u ON u.id = b.guest_id"
        f" WHERE {column} = %s ORDER BY b.check_in DESC",
        (session["user_id"],), fetch=True)
    return render_template("bookings.html", bookings=bookings, today=date.today())


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
def cancel_booking(booking_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    run_query(
        "UPDATE bookings SET status = 'cancelled'"
        " WHERE id = %s AND guest_id = %s AND check_in > %s",
        (booking_id, session["user_id"], date.today()))
    flash("Booking cancelled.")
    return redirect(url_for("my_bookings"))


@app.route("/bookings/<int:booking_id>/review", methods=["POST"])
def add_review(booking_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    rating = request.form.get("rating", "")
    comment = request.form.get("comment", "").strip()[:1000]
    if rating not in ("1", "2", "3", "4", "5"):
        abort(400)
    # Only this guest's own confirmed stay that has already ended
    rows = run_query(
        "SELECT id FROM bookings WHERE id = %s AND guest_id = %s"
        " AND status = 'confirmed' AND check_out <= %s",
        (booking_id, session["user_id"], date.today()), fetch=True)
    if not rows:
        abort(403)
    try:
        run_query("INSERT INTO reviews (booking_id, rating, comment) VALUES (%s, %s, %s)",
                  (booking_id, int(rating), comment))
        flash("Thanks for your review.")
    except mysql.connector.IntegrityError:
        flash("You already reviewed this stay.")
    return redirect(url_for("my_bookings"))


def admin_only(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        # Always check the database, not only the session
        rows = run_query("SELECT is_admin FROM users WHERE id = %s",
                         (session["user_id"],), fetch=True)
        if not rows or not rows[0]["is_admin"]:
            abort(403)
        return view(*args, **kwargs)

    return wrapper


@app.route("/admin")
@admin_only
def admin():
    hosts = run_query(
        "SELECT id, name, email, is_approved FROM users WHERE role = 'host'"
        " ORDER BY is_approved, id DESC", fetch=True)
    return render_template("admin.html", hosts=hosts)


@app.route("/admin/hosts/<int:user_id>", methods=["POST"])
@admin_only
def set_approval(user_id):
    approved = 1 if request.form.get("approved") == "1" else 0
    run_query("UPDATE users SET is_approved = %s WHERE id = %s AND role = 'host'",
              (approved, user_id))
    flash("Host updated.")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    app.run(debug=True)