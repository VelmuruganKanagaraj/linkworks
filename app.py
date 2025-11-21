from flask import Flask, render_template, request, redirect, url_for, flash, session, send_from_directory
import os
import json
import uuid
from datetime import datetime

from werkzeug.utils import secure_filename

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader

from PIL import Image, ImageDraw, ImageFont

app = Flask(__name__)
app.secret_key = "linkworks-secret-key"

BASE_DIR = os.path.dirname(__file__)
DATA_FILE = os.path.join(BASE_DIR, "data.json")
CERT_FOLDER = os.path.join(BASE_DIR, "generated_certificates")
LOGO_PATH = os.path.join(BASE_DIR, "static", "img", "logo-linkworks.png")
SIGN_PATH = os.path.join(BASE_DIR, "static", "img", "signature.png")
POST_IMG_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "posts")
PROFILE_IMG_FOLDER = os.path.join(BASE_DIR, "static", "uploads", "profiles")

os.makedirs(CERT_FOLDER, exist_ok=True)
os.makedirs(POST_IMG_FOLDER, exist_ok=True)
os.makedirs(PROFILE_IMG_FOLDER, exist_ok=True)

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif"}


# ------------ Data helpers ------------
def load_data():
    if not os.path.exists(DATA_FILE):
        data = {
            "users": [],
            "instructors": [],
            "courses": [],
            "posts": [],
            "certificates": [],
            "enrollments": [],
            "notifications": [],
            "next_cert_number": 1,
        }
        # default admin
        data["users"].append({
            "id": 1,
            "name": "Super Admin",
            "email": "admin@linkworks.local",
            "password": "admin123",
            "role": "admin",
            "headline": "Platform Administrator",
            "bio": "",
            "location": "",
            "profile_photo": "",
        })
        save_data(data)
        return data
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("certificates", [])
    data.setdefault("enrollments", [])
    data.setdefault("notifications", [])
    data.setdefault("next_cert_number", 1)
    return data


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def current_user():
    if "user_id" not in session:
        return None
    data = load_data()
    for u in data.get("users", []):
        if u.get("id") == session["user_id"]:
            return u
    return None


def login_required(role=None):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user:
                flash("Please log in to continue.")
                return redirect(url_for("login"))
            if role and user.get("role") != role:
                flash("You do not have permission to access that page.")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)
        wrapper.__name__ = fn.__name__
        return wrapper
    return decorator


@app.context_processor
def inject_user_and_notifications():
    user = current_user()
    unread = 0
    if user and user.get("role") == "instructor":
        data = load_data()
        unread = len(
            [
                n
                for n in data.get("notifications", [])
                if n.get("instructor_user_id") == user.get("id") and not n.get("read")
            ]
        )
    return dict(user=user, unread_notifications=unread)


def save_image(file, folder):
    if not file or not file.filename:
        return ""
    filename = secure_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return ""
    new_name = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(folder, new_name)
    file.save(path)
    return new_name


def generate_cert_id(data):
    num = data.get("next_cert_number", 1)
    cert_id = f"LWCERT-{datetime.now().strftime('%Y%m%d')}-{num:04d}"
    data["next_cert_number"] = num + 1
    return cert_id


def generate_certificate_pdf(style, student_name, course_title, cert_id, filename):
    """Generate PDF certificate with logo and signature."""
    path = os.path.join(CERT_FOLDER, filename)
    c = canvas.Canvas(path, pagesize=landscape(A4))
    width, height = landscape(A4)

    # background
    c.setFillColorRGB(0.97, 0.98, 1)
    c.rect(0, 0, width, height, fill=1, stroke=0)

    # border
    if style == "modern_blue":
        c.setStrokeColorRGB(0.11, 0.24, 0.5)
        c.setLineWidth(6)
    else:
        c.setStrokeColor(colors.gold)
        c.setLineWidth(8)
    c.rect(20, 20, width - 40, height - 40)

    # logo
    if os.path.exists(LOGO_PATH):
        try:
            c.drawImage(ImageReader(LOGO_PATH), width / 2 - 60, height - 170,
                        width=120, preserveAspectRatio=True, mask="auto")
        except Exception as e:
            print("Logo draw error:", e)

    # title
    if style == "modern_blue":
        c.setFont("Helvetica-Bold", 32)
        c.setFillColorRGB(0.1, 0.2, 0.5)
        title = "Linkworks Certificate of Completion"
    else:
        c.setFont("Times-Bold", 34)
        c.setFillColor(colors.darkgoldenrod)
        title = "Certificate of Excellence"
    c.drawCentredString(width / 2, height - 210, title)

    c.setFont("Helvetica", 16)
    c.setFillColor(colors.black)
    c.drawCentredString(width / 2, height - 250, "This is proudly presented to")

    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(width / 2, height - 290, student_name)

    c.setFont("Helvetica", 14)
    c.drawCentredString(width / 2, height - 320, "for successfully completing the course")
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width / 2, height - 345, f'"{course_title}"')

    date_text = f"Issued on: {datetime.now().strftime('%Y-%m-%d')}"
    id_text = f"Certificate ID: {cert_id}"
    c.setFont("Helvetica", 10)
    c.drawString(60, 50, date_text)
    c.drawRightString(width - 60, 50, id_text)

    # signature block
    sig_y = 120
    c.setStrokeColor(colors.black)
    c.setLineWidth(2)
    c.line(width - 280, sig_y, width - 80, sig_y)

    if os.path.exists(SIGN_PATH):
        try:
            c.drawImage(ImageReader(SIGN_PATH), width - 260, sig_y + 10,
                        width=160, preserveAspectRatio=True, mask="auto")
        except Exception as e:
            print("Sign draw error:", e)

    c.setFont("Helvetica", 12)
    c.drawString(width - 260, sig_y - 18, "Authorized Signatory")
    c.drawString(width - 260, sig_y - 34, "Linkworks")

    c.showPage()
    c.save()
    return path


def generate_certificate_image(style, student_name, course_title, cert_id, filename):
    """Generate PNG image certificate."""
    path = os.path.join(CERT_FOLDER, filename)
    W, H = 1600, 1131
    if style == "modern_blue":
        bg_color = (244, 247, 254)
        border_color = (35, 64, 120)
    else:
        bg_color = (254, 251, 240)
        border_color = (193, 150, 47)

    img = Image.new("RGB", (W, H), bg_color)
    draw = ImageDraw.Draw(img)

    border_width = 6 if style == "modern_blue" else 10
    for i in range(border_width):
        draw.rectangle([20 + i, 20 + i, W - 20 - i, H - 20 - i], outline=border_color)

    try:
        font_title = ImageFont.truetype("arial.ttf", 60)
        font_sub = ImageFont.truetype("arial.ttf", 32)
        font_body = ImageFont.truetype("arial.ttf", 28)
        font_small = ImageFont.truetype("arial.ttf", 20)
    except Exception:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_small = ImageFont.load_default()

    # logo
    if os.path.exists(LOGO_PATH):
        try:
            logo = Image.open(LOGO_PATH).convert("RGBA")
            lw = 220
            ratio = lw / logo.width
            logo = logo.resize((lw, int(logo.height * ratio)))
            img.paste(logo, (W // 2 - lw // 2, 120), logo)
        except Exception as e:
            print("Logo image error:", e)

    title = "Linkworks Certificate of Completion" if style == "modern_blue" else "Certificate of Excellence"
    tw, th = draw.textsize(title, font=font_title)
    draw.text(((W - tw) // 2, 260), title, fill=border_color, font=font_title)

    sub = "This is proudly presented to"
    sw, sh = draw.textsize(sub, font=font_sub)
    draw.text(((W - sw) // 2, 350), sub, fill=(0, 0, 0), font=font_sub)

    nw, nh = draw.textsize(student_name, font=font_title)
    draw.text(((W - nw) // 2, 410), student_name, fill=(0, 0, 0), font=font_title)

    text1 = "for successfully completing the course"
    t1w, t1h = draw.textsize(text1, font=font_body)
    draw.text(((W - t1w) // 2, 500), text1, fill=(0, 0, 0), font=font_body)

    text2 = f'"{course_title}"'
    t2w, t2h = draw.textsize(text2, font=font_body)
    draw.text(((W - t2w) // 2, 540), text2, fill=(0, 0, 0), font=font_body)

    date_text = f"Issued on: {datetime.now().strftime('%Y-%m-%d')}"
    id_text = f"Certificate ID: {cert_id}"
    draw.text((60, H - 80), date_text, fill=(60, 60, 60), font=font_small)
    idw, _ = draw.textsize(id_text, font=font_small)
    draw.text((W - 60 - idw, H - 80), id_text, fill=(60, 60, 60), font=font_small)

    sig_y = H - 200
    draw.line((W - 380, sig_y, W - 80, sig_y), fill=border_color, width=3)
    if os.path.exists(SIGN_PATH):
        try:
            sign = Image.open(SIGN_PATH).convert("RGBA")
            swidth = 220
            ratio = swidth / sign.width
            sign = sign.resize((swidth, int(sign.height * ratio)))
            img.paste(sign, (W - 360, sig_y - 120), sign)
        except Exception as e:
            print("Sign image error:", e)
    draw.text((W - 360, sig_y + 10), "Authorized Signatory", fill=(0, 0, 0), font=font_small)
    draw.text((W - 360, sig_y + 35), "Linkworks", fill=(0, 0, 0), font=font_small)

    img.save(path, "PNG")
    return path


def add_enrollment_notification(data, enrollment):
    notifs = data.setdefault("notifications", [])
    new_id = len(notifs) + 1
    notifs.append({
        "id": new_id,
        "type": "enrollment",
        "instructor_user_id": enrollment.get("instructor_user_id"),
        "student_name": enrollment.get("student_name"),
        "student_email": enrollment.get("student_email"),
        "course_title": enrollment.get("course_title"),
        "created_at": enrollment.get("date"),
        "read": False,
    })


def send_email(to_email, subject, body):
    if not to_email:
        return
    # demo only: print to console
    print(f"[EMAIL] To: {to_email}\nSubject: {subject}\n{body}\n")


# ------------ Public routes ------------
@app.route("/")
def index():
    data = load_data()
    courses = data.get("courses", [])
    posts = sorted(data.get("posts", []), key=lambda p: p.get("created_at", ""), reverse=True)[:4]
    return render_template("index.html", courses=courses, posts=posts, active_page="home")


@app.route("/courses")
def courses():
    data = load_data()
    return render_template("courses.html", courses=data.get("courses", []), active_page="courses")


@app.route("/instructors")
def instructors():
    data = load_data()
    return render_template("instructors.html", instructors=data.get("instructors", []), active_page="instructors")


@app.route("/posts")
def posts():
    data = load_data()
    posts = sorted(data.get("posts", []), key=lambda p: p.get("created_at", ""), reverse=True)
    return render_template("posts.html", posts=posts, active_page="posts")


@app.route("/network")
def network():
    return render_template("network.html", active_page="network")


@app.route("/jobs")
def jobs():
    return render_template("jobs.html", active_page="jobs")


@app.route("/messages")
def messages():
    return render_template("messages.html", active_page="messages")


@app.route("/about")
def about():
    return render_template("about.html", active_page="about")


# ------------ Auth ------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        data = load_data()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role")

        if role not in ["student", "instructor"]:
            flash("Invalid role.")
            return redirect(url_for("register"))

        if any(u.get("email") == email for u in data.get("users", [])):
            flash("Email already registered.")
            return redirect(url_for("register"))

        new_id = max([u.get("id", 0) for u in data.get("users", [])] + [0]) + 1
        user = {
            "id": new_id,
            "name": name,
            "email": email,
            "password": password,
            "role": role,
            "headline": "",
            "bio": "",
            "location": "",
            "profile_photo": "",
        }
        data.setdefault("users", []).append(user)

        if role == "instructor":
            inst_id = len(data.get("instructors", [])) + 1
            data.setdefault("instructors", []).append({
                "id": inst_id,
                "name": name,
                "tech": "",
                "price_per_course": "",
                "duration_weeks": "",
                "bio": "",
                "user_id": new_id,
            })

        save_data(data)
        flash("Registration successful. Please log in.")
        return redirect(url_for("login"))

    return render_template("auth/register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        data = load_data()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = next((u for u in data.get("users", []) if u.get("email") == email and u.get("password") == password), None)
        if not user:
            flash("Invalid email or password.")
            return redirect(url_for("login"))
        session["user_id"] = user["id"]
        flash("Logged in successfully.")
        return redirect(url_for("index"))
    return render_template("auth/login.html")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    flash("You have been logged out.")
    return redirect(url_for("index"))


# ------------ Profile ------------
@app.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    user = current_user()
    data = load_data()
    db_user = next((u for u in data.get("users", []) if u.get("id") == user["id"]), None)

    if request.method == "POST" and db_user:
        db_user["name"] = request.form.get("name", db_user["name"])
        db_user["headline"] = request.form.get("headline", db_user.get("headline", ""))
        db_user["location"] = request.form.get("location", db_user.get("location", ""))
        db_user["bio"] = request.form.get("bio", db_user.get("bio", ""))

        file = request.files.get("profile_photo")
        new_photo = save_image(file, PROFILE_IMG_FOLDER)
        if new_photo:
            db_user["profile_photo"] = new_photo

        save_data(data)
        session["user_id"] = db_user["id"]
        flash("Profile updated.")
        return redirect(url_for("profile"))

    return render_template("profile.html", user=db_user, active_page="profile")


# ------------ Posts (social) ------------
@app.route("/posts/create", methods=["GET", "POST"])
@login_required()
def create_post():
    user = current_user()
    data = load_data()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        subject = request.form.get("subject", "").strip()
        content = request.form.get("content", "").strip()
        image_file = request.files.get("image")
        img_name = save_image(image_file, POST_IMG_FOLDER)

        new_post = {
            "id": len(data.get("posts", [])) + 1,
            "user_id": user["id"],
            "user_name": user["name"],
            "role": user["role"],
            "title": title,
            "subject": subject,
            "content": content,
            "image": img_name,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        data.setdefault("posts", []).append(new_post)
        save_data(data)
        flash("Post published.")
        return redirect(url_for("posts"))

    return render_template("create_post.html")


# ------------ Instructor dashboard & notifications ------------
@app.route("/instructor/dashboard")
@login_required(role="instructor")
def instructor_dashboard():
    data = load_data()
    user = current_user()
    inst = next((i for i in data.get("instructors", []) if i.get("user_id") == user["id"]), None)
    if not inst:
        flash("Instructor profile not found.")
        return redirect(url_for("index"))
    my_courses = [c for c in data.get("courses", []) if c.get("instructor_user_id") == user["id"]]
    my_posts = [p for p in data.get("posts", []) if p.get("user_id") == user["id"]]
    my_enrollments = [e for e in data.get("enrollments", []) if e.get("instructor_user_id") == user["id"]]
    my_enrollments.sort(key=lambda e: e.get("date", ""), reverse=True)
    return render_template(
        "instructor/dashboard.html",
        instructor=inst,
        courses=my_courses,
        posts=my_posts,
        enrollments=my_enrollments,
    )


@app.route("/instructor/notifications")
@login_required(role="instructor")
def instructor_notifications():
    data = load_data()
    user = current_user()
    all_notifs = [n for n in data.get("notifications", []) if n.get("instructor_user_id") == user["id"]]
    all_notifs.sort(key=lambda n: n.get("created_at", ""), reverse=True)
    for n in all_notifs:
        n["read"] = True
    save_data(data)
    return render_template("instructor/notifications.html", notifications=all_notifs, active_page="notifications")


@app.route("/instructor/add_course", methods=["POST"])
@login_required(role="instructor")
def instructor_add_course():
    data = load_data()
    user = current_user()
    inst = next((i for i in data.get("instructors", []) if i.get("user_id") == user["id"]), None)
    if not inst:
        flash("Instructor profile not found.")
        return redirect(url_for("instructor_dashboard"))

    course = {
        "id": len(data.get("courses", [])) + 1,
        "title": request.form.get("title"),
        "tech": request.form.get("tech"),
        "level": request.form.get("level"),
        "duration_weeks": request.form.get("duration_weeks"),
        "price": request.form.get("price"),
        "instructor_name": inst["name"],
        "instructor_user_id": user["id"],
        "description": request.form.get("description"),
        "live_link": request.form.get("live_link") or "",
        "live_schedule": request.form.get("live_schedule") or "",
    }
    data.setdefault("courses", []).append(course)
    save_data(data)
    flash("Course created successfully.")
    return redirect(url_for("instructor_dashboard"))


# ------------ Admin & certificates ------------
@app.route("/admin")
@login_required(role="admin")
def admin_dashboard():
    data = load_data()
    users = data.get("users", [])
    courses = data.get("courses", [])
    posts_data = data.get("posts", [])
    certs = data.get("certificates", [])
    enrollments = data.get("enrollments", [])

    total_users = len(users)
    total_students = len([u for u in users if u.get("role") == "student"])
    total_instructors = len([u for u in users if u.get("role") == "instructor"])
    total_courses = len(courses)
    total_posts = len(posts_data)
    total_certs = len(certs)
    total_enrollments = len(enrollments)

    latest_posts = sorted(posts_data, key=lambda p: p.get("created_at", ""), reverse=True)[:5]

    return render_template(
        "admin_dashboard.html",
        stats={
            "total_users": total_users,
            "total_students": total_students,
            "total_instructors": total_instructors,
            "total_courses": total_courses,
            "total_posts": total_posts,
            "total_certs": total_certs,
            "total_enrollments": total_enrollments,
        },
        latest_posts=latest_posts,
    )


@app.route("/admin/certificates", methods=["GET", "POST"])
@login_required(role="admin")
def admin_certificates():
    data = load_data()
    certs = data.get("certificates", [])
    if request.method == "POST":
        student_name = request.form.get("student_name", "").strip()
        course_title = request.form.get("course_title", "").strip()
        style = request.form.get("style", "modern_blue")
        fmt = request.form.get("format", "pdf")
        action = request.form.get("action")

        if not student_name or not course_title:
            flash("Student name and course title are required.")
            return redirect(url_for("admin_certificates"))

        cert_id = generate_cert_id(data)
        issue_date = datetime.now().strftime("%Y-%m-%d")

        if action == "preview":
            return render_template(
                "certificates/preview.html",
                student_name=student_name,
                course_title=course_title,
                style=style,
                cert_id=cert_id,
                issue_date=issue_date,
            )
        else:
            if fmt == "pdf":
                filename = f"{cert_id}.pdf"
                generate_certificate_pdf(style, student_name, course_title, cert_id, filename)
            else:
                filename = f"{cert_id}.png"
                generate_certificate_image(style, student_name, course_title, cert_id, filename)

            certs.append({
                "cert_id": cert_id,
                "student_name": student_name,
                "course_title": course_title,
                "style": style,
                "format": fmt,
                "filename": filename,
                "issued_on": issue_date,
            })
            data["certificates"] = certs
            save_data(data)
            flash(f"Certificate generated: {cert_id}")
            return redirect(url_for("admin_certificates"))

    return render_template("certificates/admin_list.html", certificates=certs)


@app.route("/certificate/<cert_id>")
def download_certificate(cert_id):
    data = load_data()
    certs = data.get("certificates", [])
    cert = next((c for c in certs if c.get("cert_id") == cert_id), None)
    if not cert:
        flash("Certificate not found.")
        return redirect(url_for("admin_certificates"))
    return send_from_directory(CERT_FOLDER, cert["filename"], as_attachment=True)


# ------------ Checkout & enrollment ------------
@app.route("/courses/<int:course_id>/checkout")
@login_required(role="student")
def course_checkout(course_id):
    data = load_data()
    course = next((c for c in data.get("courses", []) if c.get("id") == course_id), None)
    if not course:
        flash("Course not found.")
        return redirect(url_for("courses"))
    return render_template("checkout.html", course=course)


@app.route("/courses/<int:course_id>/enroll")
@login_required(role="student")
def enroll_course(course_id):
    data = load_data()
    user = current_user()
    course = next((c for c in data.get("courses", []) if c.get("id") == course_id), None)
    if not course:
        flash("Course not found.")
        return redirect(url_for("courses"))

    enrollments = data.setdefault("enrollments", [])
    new_id = len(enrollments) + 1
    enrollment = {
        "id": new_id,
        "student_id": user["id"],
        "student_name": user["name"],
        "student_email": user["email"],
        "course_id": course["id"],
        "course_title": course["title"],
        "instructor_user_id": course.get("instructor_user_id"),
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    enrollments.append(enrollment)
    add_enrollment_notification(data, enrollment)

    # email to instructor (demo)
    instructor = next((u for u in data.get("users", []) if u.get("id") == course.get("instructor_user_id")), None)
    if instructor:
        subject = f"New enrollment for {course['title']}"
        body = f"Student: {user['name']} ({user['email']})\nCourse: {course['title']}\nDate: {enrollment['date']}"
        send_email(instructor.get("email"), subject, body)

    save_data(data)
    flash("Enrollment successful. Instructor will be notified.")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(debug=True)
