# GarageLog demo

GarageLog's existing Lambda/MongoDB implementation is unchanged. This isolated demo reuses the vehicle domain fields from the existing backend and fills out the app flow with React/Vite and a loopback-only Python + SQLite API. It needs no credentials, AWS account, MongoDB server, or paid infrastructure.

## Run the full app locally

Requires Node.js 20.19+ or 22.12+ and Python 3.10+.

```sh
cd demo
npm ci
npm run build
python3 server.py
```

Open http://127.0.0.1:8765 and click **Create an account**. Use any test email in valid email format. The server doesn't send email. Your data is saved to `demo/garage.sqlite3` and scoped to that signed-in account. A second registered account gets its own garage. `GARAGELOG_DB` overrides the database path and `PORT` changes the listener port. Stop the server with Ctrl-C. Do not expose the demo server to the Internet: it does not provide production TLS, rate limits, account recovery or identity verification.

To try it in a Vite development session, run `python3 server.py` on its default port and then `npm run dev` in another terminal. The Vite server proxies API requests to Python.

## Optional: a private phone-and-laptop test

Keep the default local setup unless you already have a trusted, access-restricted HTTPS reverse proxy running on the same machine. Configure the proxy to pass the original `Host` header to `127.0.0.1:8765`, and use the built app rather than the Vite development server.

```sh
GARAGELOG_PRIVATE_ORIGIN=https://garage.example.test python3 server.py
```

Replace the example with the proxy's exact hostname and use its default HTTPS port, without a trailing slash. In this mode the Python server still listens only on IPv4 loopback, rejects other hosts, requires the matching HTTPS Origin on writes, and uses Secure session cookies. It does not use forwarding headers to decide what to trust. Open the HTTPS URL from both devices and sign into the same GarageLog account to test that they share data.

The proxy supplies TLS and limits who can reach the app. This setting does not install a proxy, change sharing, or make the demo safe for public access. Keep the database file on the host and back it up before using real data.

For a solo trial, create your account while running locally, then restart with the **same database** and `GARAGELOG_ALLOW_SIGNUP=0` before enabling the proxy. New registrations are blocked by the server; existing accounts and sessions still work. Unset the variable or set it to `1` to reopen registration. Keep the proxy's access restrictions in place either way.

## Back up the garage before using real data

From `demo`, choose a new filename in an existing private directory on a local drive that supports hard links (such as ext4 or NTFS):

```sh
python3 backup_db.py "$HOME/garagelog-backup.sqlite3"
```

Use the same `GARAGELOG_DB` value as your running server if you changed it. This takes a consistent snapshot using SQLite while the server runs. Existing files are never overwritten. The backup contains vehicle history and account password hashes, but not active sessions. Keep it private, out of Git, and preferably on a separate encrypted drive after verifying it.

To test recovery without touching the live database, make a separate working copy of the backup and start a second, loopback-only instance pointed at it:

```sh
cp "$HOME/garagelog-backup.sqlite3" "$HOME/garagelog-restore-test.sqlite3"
env -u GARAGELOG_PRIVATE_ORIGIN GARAGELOG_DB="$HOME/garagelog-restore-test.sqlite3" PORT=8766 python3 server.py
```

Use a new filename for the working copy. Open http://127.0.0.1:8766, sign in again and check a vehicle and its history. Stop the test server afterward. The active database is not replaced.

## Try the browser-only sample demo

```sh
npm run build -- --mode preview
npm run dev -- --mode preview
```

The preview has a fictional garage, requires no separate GarageLog sign-in, and saves changes in local storage on the current browser. It does not sync across devices or use the SQLite account system. Use **Reset sample data** to start over or **Export garage** for a JSON copy.

## Try this flow

1. Add a vehicle with make, model, year, and odometer.
2. Log a service with mileage, date, cost, and an optional future reminder by mileage or date.
3. Track a problem, use **Edit** to rename it or revise possible fixes while it is open, and record what worked when you resolve it.
4. Search service history or filter problems by open/resolved. Update the odometer from the overview to see reminders react. For services with a due date, **Add to calendar** downloads an all-day event (.ics) for manual import. It is a one-time copy, not a live calendar sync; mileage-only reminders stay in GarageLog.
5. Export your garage. For repeat work, use the same service title (for example, “Engine oil & filter”); the newest recorded service in that category controls the next reminder.

## Check it

```sh
python3 -m unittest -v test_server.py test_backup_db.py
npm run build
```

The HTTP integration test covers authentication, persistence, protected writes, and two-account data isolation. For production, replace the preview API with the authenticated service, migrate the demo storage to the intended hosted backend, add recovery/rate limiting and deployment configuration, and test it in a real hosted environment. No AWS resources were changed or deployed by this demo.
