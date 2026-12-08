"""
Listings — FR-4, FR-5, FR-6.

A sale must have a price, a trade or giveaway must not.
"""

import os
import secrets

from flask import Blueprint, flash, redirect, render_template, request, url_for, abort
from werkzeug.utils import secure_filename

from app import db

from app.auth import current_user_id, require_verified

bp = Blueprint("listings", __name__)

CONDITIONS = ("like_new", "good", "fair")
LISTING_TYPES = ("sale", "trade", "giveaway")
ALLOWED_IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_PHOTOS = 5
MAX_PHOTO_BYTES = 5 * 1024 * 1024

_IMAGE_SIGNATURES = {
    ".jpg":  b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png":  b"\x89PNG\r\n\x1a\n",
}


@bp.get("/create_listing")
@require_verified
def create_listing_form():

    courses = db.query_all(
        "SELECT id, course_number, title FROM courses ORDER BY course_number"
    )
    return render_template("create_listing.html", courses=courses, form={})


@bp.post("/create_listing")
@require_verified
def create_listing_submit():


    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    edition = request.form.get("edition", "").strip()
    isbn = request.form.get("isbn", "").strip()
    retail_price = request.form.get("retail_price", "").strip()
    asking_price = request.form.get("price", "").strip()

    
    condition = request.form.get("condition", "")
    listing_type = request.form.get("listing_type", "")
    description = request.form.get("description", "").strip()
    course_id = request.form.get("course_id", type=int)

    # FIXED: getlist, not get - the form allows up to 5 photos.
    textbook_images = [
        f for f in request.files.getlist("textbook_image") if f and f.filename
    ]

    errors = []
    if not title:
        errors.append("a title is required")
    if not author:
        errors.append("an author name is required")
    if not edition:
        errors.append("an edition number is required")
    if not isbn:
        errors.append("an isbn number is required")
    if not description:
        errors.append("a description is required")
    if not textbook_images:
        errors.append("Please submit a picture of your textbook")
    else:
        errors.extend(validate_photos(textbook_images))

    
    if condition not in CONDITIONS:
        errors.append("please choose a condition")
    if listing_type not in LISTING_TYPES:
        errors.append("please choose a type of listing")

    
    price = None
    if listing_type == "sale":
        try:
            price = round(float(asking_price), 2)
        except ValueError:
            price = None
        if price is None or price <= 0:
            errors.append("please enter the price you want for the textbook")
    elif asking_price:
        errors.append("free and trade listings can't have a price")

    
    retail = None
    if retail_price:
        try:
            retail = round(float(retail_price), 2)
        except ValueError:
            errors.append("the retail price has to be a number")

    if errors:
        for e in errors:
            flash(e, "error")
        # FIXED: courses has to be passed here too, or the dropdown is
        # empty when the form comes back with errors.
        courses = db.query_all(
            "SELECT id, course_number, title FROM courses ORDER BY course_number"
        )
        return render_template(
            "create_listing.html", courses=courses, form=request.form
        ), 400

    
    material = db.execute(
        """
        INSERT INTO materials (title, author, edition, isbn, retail_price)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (isbn) DO UPDATE SET isbn = EXCLUDED.isbn
        RETURNING id
        """,
        (title, author, edition, isbn, retail),
    )
    material_id = material["id"]

   
    listing = db.execute(
        """
        INSERT INTO listings
            (seller_id, material_id, course_id, title, isbn,
             price, condition, listing_type, description)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            current_user_id(), material_id, course_id or None, title, isbn,
            price, condition, listing_type, description,
        ),
    )
    listing_id = listing["id"]

    
    save_photos(listing_id, textbook_images)

    flash("Your listing is live.", "ok")
    return redirect(url_for("search.search", q=title))


def validate_photos(uploads) -> list[str]:
    """FR-5 — check type, size and content before anything hits the database."""
    errors = []

    if len(uploads) > MAX_PHOTOS:
        errors.append(f"please attach at most {MAX_PHOTOS} photos")

    for upload in uploads[:MAX_PHOTOS]:
        label = upload.filename or "that file"
        ext = os.path.splitext(secure_filename(upload.filename))[1].lower()

        if ext not in ALLOWED_IMAGES:
            errors.append(f'"{label}" has to be a jpg, png or webp image')
            continue

        upload.stream.seek(0, os.SEEK_END)
        size = upload.stream.tell()
        upload.stream.seek(0)

        if size == 0:
            errors.append(f'"{label}" is empty')
            continue
        if size > MAX_PHOTO_BYTES:
            errors.append(f'"{label}" is larger than 5 MB')
            continue

        header = upload.stream.read(12)
        upload.stream.seek(0)

        if ext == ".webp":
            looks_right = header[:4] == b"RIFF" and header[8:12] == b"WEBP"
        else:
            looks_right = header.startswith(_IMAGE_SIGNATURES[ext])

        if not looks_right:
            errors.append(f'"{label}" doesn\'t look like a real image file')

    return errors


def save_photos(listing_id, uploads):
    """FR-5 — save up to five photos and record them against the listing."""
    folder = os.path.join("app", "static", "uploads")
    os.makedirs(folder, exist_ok=True)

    for order, upload in enumerate(uploads[:MAX_PHOTOS]):
        ext = os.path.splitext(secure_filename(upload.filename))[1].lower()
        name = f"{secrets.token_hex(16)}{ext}"
        upload.save(os.path.join(folder, name))

        db.execute(
            """
            INSERT INTO listing_photos (listing_id, url, display_order)
            VALUES (%s, %s, %s)
            """,
            (listing_id, f"/static/uploads/{name}", order),
        )

@bp.get("/listings/seller/<int:seller_id>")
@require_verified
def seller_listings(seller_id):

    listings = db.query_all(
        """
        SELECT
            l.id,
            l.title,
            l.price,
            l.listing_type,
            p.url AS thumbnail_url
        FROM listings l
        LEFT JOIN listing_photos p
            ON l.id = p.listing_id AND p.display_order = 0
        WHERE l.seller_id = %s
        ORDER BY l.id DESC
        """,
        (seller_id,),
    )
    return render_template("seller_listings.html", listings=listings, is_owner=(seller_id == current_user_id()),
    )

@bp.get("/listings/<int:listing_id>")
def listing_detail(listing_id):
    listing = db.query_one(
        """
        SELECT
            l.*,
            m.author,
            m.edition,
            m.retail_price,
            c.course_number,
            c.title AS course_title
        FROM listings l
        LEFT JOIN materials m on l.material_id = m.id
        LEFT JOIN courses c on l.course_id = c.id
        WHERE l.id = %s
        """,
        (listing_id,),
    )

    if not listing:
        abort(404)

    photos = db.query_all(
        """
        SELECT url
        FROM listing_photos
        WHERE listing_id = %s
        ORDER BY display_order ASC
        """,
        (listing_id,),
    )

    is_owner = (current_user_id() == listing["seller_id"])
    return render_template("listing_detail.html", listing=listing, photos=photos, is_owner=is_owner)

@bp.post("/listings/<int:listing_id>/delete")
@require_verified
def delete_listing(listing_id):
    listing = db.query_one("SELECT * FROM listings WHERE id = %s", (listing_id,))
    if not listing:
        abort(404)
    if listing["seller_id"] != current_user_id():
        abort(403)

    db.execute("UPDATE listings SET status = 'removed' WHERE id = %s", (listing_id,))
    flash("Your listing was deleted", "ok")
    return redirect(url_for("listings.seller_listings", seller_id=current_user_id())) 

@bp.get("/listings/<int:listing_id>/edit")
@require_verified
def edit_listing_form(listing_id):
    listing = db.query_one(
        """
        SELECT l.*, m.author, m.edition, m.retail_price
        FROM listings l
        LEFT JOIN materials m ON l.material_id = m.id
        WHERE I.id = %s
        """,
        (listing_id,),
    )

    if not listing:
        abort(404)
    if listing["seller_id"] != current_user_id():
        abort(403)

    courses = db.query_all(
        "SELECT id, course_number, title FROM courses ORDER BY course_number"
    )
    return render_template(
        "edit_listing.html", listing=listing, courses=courses, form=listing
    )

@bp.post("/listings/<int:listing_id>/edit")
@require_verified
def edit_listing_submit(listing_id):
    listing = db.query_one ("SELECT * FROM listings WHERE id = %s", (listing_id,))
    if not listing:
        abort(404)
    if listing["seller_id"] != current_user_id():
        abort(403)

    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    edition = request.form.get("edition", "").strip()
    isbn = request.form.get("isbn", "").strip()
    retail_price = request.form.get("retail_price", "").strip()
    asking_price = request.form.get("price", "").strip()
    condition = request.form.get("condition", "")
    listing_type = request.form.get("listing_type", "")
    description = request.form.get("description", "").strip()
    course_id = request.form.get("course_id", type=int)

    errors = []
    if not title:
        errors.append("please enter title")
    if not author:
        errors.append("please enter author name")
    if not edition:
        errors.append("please enter the edition number")
    if not isbn:
        errors.append("please enter an ibn number")
    if not description:
        errors.append("please enter a book description")
    elif len(description) > 1000:
        errors.append("Description can't be over 1000 characters")
    if condition not in CONDITIONS:
        errors.append("Please select the Books condition")
    if listing_type not in LISTING_TYPES:
        errors.append("Please select if youd like to sell give away or trade this book")

    price = None
    if listing_type == "sale":
        try:
            price = round(float(asking_price), 2)
        except ValueError:
            price = None
        if price is None or price <= 0:
            errors.append("please enter the price you want for the textbook")
    elif asking_price:
        errors.append("free and trade listings can't have a price")
    
    retail = None
    if retail_price:
        try:
            retail = round(float(retail_price), 2)
        except ValueError:
            errors.append("Please enter a number")

    if errors:
        for e in errors:
            flash(e, "error")
        courses = db.query_all(
            "SELECT id, course_number, title FROM courses ORDER BY course_number"
        )
        return render_template("edit_listing.html", listing=listing, courses=courses, form=request.form),400

    material = db.execute(
        """
        INSERT INTO materials (title, author, edition, isbn, retail_price)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (isbn) DO UPDATE SET
            title = EXCLUDED.title,
            author = EXCLUDED.author,
            edition = EXCLUDED.edition,
            retail_price = EXCLUDED.retail_price
        RETURNING id
        """,
        (title, author, edition, isbn, retail),
    )

    material_id = material["id"]

    db.execute(
        """
        UPDATE listings
        SET material_id = %s,
            course_id = %s,
            title = %s,
            isbn = %s,
            price = %s,
            condition = %s,
            description = %s,
            listing_type = %s
        WHERE id = %s
        """,
        (
            material_id, course_id or None, title, isbn, price, 
            condition, description, listing_type, listing_id
        ),
    )

    flash("listing updated!", "ok")
    return redirect(url_for("listings.listing_detail", listing_id=listing_id))

