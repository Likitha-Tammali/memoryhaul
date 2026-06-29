# QR-protected Content App

Simple Flask app that allows multiple users to create text content and generate a QR code that points to the content URL.

When creating content you set a view password. Anyone with that password (no registration required) can view the content after entering it. The owner can optionally login to manage content, but viewing is password-based so you can distribute access by sharing the password.

Setup

1. Create and activate a Python virtualenv.

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

2. Run the app:

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

Command-line helper

You can add content and its view-password from the command line using `add_content.py`.

Example:

```powershell
venv\Scripts\python.exe add_content.py --title "Hello" --body "Secret message for Alice" --password "alice-pass" --owner alice
```

This prints the content id and view URL. If `--owner` does not exist, the script creates the user and prints a generated owner password.

QR files

After creating content the script writes a QR PNG into the `qrcodes/` folder inside the project. The QR encodes the content view URL (for example `http://127.0.0.1:5000/content/<id>`).

Optional: embed the password in the QR (convenient but less secure). You can modify `add_content.py` to add a flag `--embed-password` that appends `?pw=<urlencoded-password>` to the URL before generating the QR. If you want, I can add that flag next.

Making QR links work on other devices

Important: a QR that points to `http://127.0.0.1:5000` will only work on the machine where the server is running. To make QR links usable on other phones, the QR must encode a URL that the phone can reach (public IP, domain, or a tunneled address).

Two easy options:
- Expose your local server with `ngrok` and set the `APP_BASE_URL` environment variable so generated QR links use the ngrok URL. Example:

```powershell
ngrok http 5000
setx APP_BASE_URL "https://abcd1234.ngrok.io"
```

Then regenerate the QR (or create new content) and the QR will point to the ngrok URL.
- Deploy the app to a public host (Cloud VM, Heroku, Railway, etc.) and set `APP_BASE_URL` to your app's public URL.

Security note: embedding the password in the QR (`--embed-password`) makes access immediate but anyone with the QR can access the content. For better security, consider expiring signed tokens or one-time access links.
