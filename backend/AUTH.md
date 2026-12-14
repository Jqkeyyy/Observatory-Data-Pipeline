Sign-in and permissions
=======================

People sign in with their Google account. There is no separate sign-up:
the first time someone signs in, an account is made for them as a normal
user. User accounts have no contributor or admin privileges; an admin must
promote an applicant to Student before they can contribute.

Admins (professors) are set on the Admin page.

People listed in ADMIN_EMAILS (for example Dr. Nine) are always admins.
Nobody can remove them or turn them into normal users from the website.
Use the email of the Google account they actually sign in with.


Setting it up
-------------

1. pip install -r requirements.txt
2. python -m alembic upgrade head
3. Put the .env file from #envs in the backend folder
4. Open http://localhost:5173 in the browser
   (not 127.0.0.1, or signing in won't work)

The server still starts without the Google settings. Signing in just
shows an error until they're in the .env file.


Settings in the .env file
-------------------------

SECRET_KEY
    Keeps people signed in. Without it, everyone gets signed out
    whenever the server restarts.

GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET
    Needed for Google sign-in.

ADMIN_EMAILS
    People who are always admins. Separate emails with commas.

ALLOWED_EMAIL_DOMAINS
    Optional. Only lets these email domains sign in, for example uww.edu

PI_API_KEY
    A password the Pi uses to talk to the server. The Pi needs the
    same value.

OAUTH_REDIRECT_URI
    Only needed when the site moves off localhost.

SESSION_COOKIE_SECURE=1
    Only once the site uses https.

RATELIMIT_STORAGE_URI
    Redis URL for shared rate limits, for example redis://127.0.0.1:6379/0.
    Without it, limits use memory in each process and are not shared across workers.

TRUST_PROXY=1
    Only when the app is reachable exclusively through a trusted proxy that overwrites
    X-Forwarded-For with the client's IP. See Handoff.md for the nginx configuration.

Who can do what
---------------

Anyone, without signing in:
- Browse published images, tags and observing nights

Users (new accounts):
- No privileged actions; the public gallery remains viewable

Students (approved contributors):
- Edit image titles and add tags, including Featured; only admins can remove tags
- Change an image's target, exposure or sharpness
- Upload ZIP archives containing JPG/JPEG images or individual JPG/JPEG images
- See session schedules and download past session archives; pending-review images are excluded from their downloads
- Student uploads are tagged `pending-review` and hidden from public browsing until an admin approves them
- ZIP uploads use JPEG EXIF capture dates when available, otherwise the ZIP entry date
- Cannot delete images, manage users, or create/cancel capture sessions

Admins (professors):
- Everything Students can do
- Approve or delete pending uploads, including bulk actions from the Gallery
- Delete published images
- Pick a different capture interval (30 seconds at the fastest) and schedule or cancel capture sessions
- Make someone a Student or Admin, restore User access, or delete accounts
- Check the PostgreSQL database size
- Upload ZIP archives or individual JPG/JPEG images that are published immediately; previews are generated automatically, and low-resolution images trigger a warning

The Pi:
- Gets its jobs and uploads pictures using PI_API_KEY, not Google sign-in

Archive downloads omit deleted images. Student downloads also omit images awaiting
review. Uploads with the same filename but different contents are retained under
distinct names; retrying the same file does not create another copy.

Student/admin uploads accept at most 100 images and a 2.5 GB request per upload.
ZIPs may contain at most 2.5 GB of expanded JPEG data. Each image may be at most
256 MiB and 100 megapixels. The Pi's existing upload limits are unchanged.

Login is limited to 10 attempts per minute per IP, contributor uploads to 5 per
hour per signed-in user, and other writes to 60 per minute per signed-in user
(or IP if anonymous). The upload limit counts unsuccessful attempts too. Pi
requests are exempt. These limits do not protect public reads or replace network
DDoS protection; Redis is required for limits shared across workers.

On the Admin page:
- You can't change your own role, or a permanent admin's.
- To delete an admin, change them to User or Student first.
- A deleted person can sign in again later as a normal user.


If sign-in fails
----------------

The sign-in page shows a message. The reason is one of:
- cancelled: they closed the Google window
- unverified_email: their Google email isn't verified
- domain_not_allowed: their email isn't in ALLOWED_EMAIL_DOMAINS
- email_in_use: that email belongs to a different Google account


For developers
--------------

Frontend:
- Call the API with /api/... (not http://127.0.0.1:5000), or the
  sign-in cookie won't be sent.
- The Navbar already has the Sign In / Sign Out links (AuthLinks).
- In src/auth.js:
    useCurrentUser()     who's signed in: undefined while loading,
                         null if signed out, otherwise the user
    googleSignInUrl()    link for a "Sign in with Google" button
    signOut()            signs out

A user looks like:
    { id, email, name, picture_url, role, permanent_admin,
      created_at, last_login_at }
role is "user", "student", or "admin".

Backend: put one of these above a route.
    @login_required    anyone signed in
    @contributor_required students and admins
    @admin_required    admins only
    @pi_required       only the Pi

Inside the route, g.user is the signed-in person, and is_admin() checks
for an admin.

Errors from the server:
    401  not signed in (or the Pi sent the wrong key)
    403  signed in, but not allowed to do that


Google settings (already set up)
--------------------------------

These are in the Google Cloud Console, under Google Auth Platform.

- Clients: the sign-in address is
  http://localhost:5173/api/auth/callback
  When the site gets a real address, add that one too and set
  OAUTH_REDIRECT_URI to it.

- Audience > Test users: while the app is in Testing mode, only people
  on this list can sign in. Add everyone who needs to, or publish the
  app.
