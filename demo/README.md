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

## See where one oil change is saved

After building the frontend as above, run this from `demo` in a terminal. It runs only on this computer and creates a separate practice database, not your usual garage.

```sh
practice=$(mktemp -d)
env -u GARAGELOG_PRIVATE_ORIGIN GARAGELOG_DB="$practice/practice.sqlite3" GARAGELOG_ALLOW_SIGNUP=1 PORT=8766 python3 server.py
```

1. Open http://127.0.0.1:8766, create a test account, add a fictional Toyota 4Runner, and log a service named **Oil change**. Use made-up mileage and a test password.
2. Stop the server with Ctrl+C. In the **same terminal**, run this read-only query. It prints the car and the service title straight from the practice file, while the app is off.

   ```sh
   GARAGELOG_DB="$practice/practice.sqlite3" python3 - <<'PY'
   import json, os, sqlite3
   from contextlib import closing
   from pathlib import Path

   file = Path(os.environ["GARAGELOG_DB"]).resolve()
   with closing(sqlite3.connect(file.as_uri() + "?mode=ro", uri=True)) as db:
       for make, model, data in db.execute("""
           SELECT vehicle.make, vehicle.model, record.data
           FROM vehicle JOIN record ON vehicle.id = record.vehicle
           WHERE record.kind = 'maintenance'
       """):
           print(make, model, "|", json.loads(data)["title"])
   PY
   ```

3. Run the same server command again from that terminal. Open a private browser window at the same URL and sign in to the same test account. The oil change is still there: the browser and Python process can both start fresh because SQLite saved the record on disk.

This query is for the disposable file only. It reads the file directly, so it doesn't apply GarageLog's account filters. Stop the server when done. The database override applies only to the practice commands, so a normal launch won’t pick up the practice file.

## Optional: a private phone-and-laptop test

Keep the default local setup unless you already have a trusted, access-restricted HTTPS reverse proxy running on the same machine. Configure the proxy to pass the original `Host` header to `127.0.0.1:8765`, and use the built app rather than the Vite development server.

```sh
GARAGELOG_PRIVATE_ORIGIN=https://garage.example.test python3 server.py
```

Replace the example with the proxy's exact hostname and use its default HTTPS port, without a trailing slash. In this mode the Python server still listens only on IPv4 loopback, rejects other hosts, requires the matching HTTPS Origin on writes, and uses Secure session cookies. It does not use forwarding headers to decide what to trust. Open the HTTPS URL from both devices and sign into the same GarageLog account to test that they share data.

The proxy supplies TLS and limits who can reach the app. This setting does not install a proxy, change sharing, or make the demo safe for public access. Keep the database file on the host and back it up before using real data.

Local mode allows new registrations by default. Private HTTPS mode blocks them by default. For a solo trial, create your account locally, then use the **same database** when restarting in private mode. Existing accounts can still sign in. `GARAGELOG_ALLOW_SIGNUP=0` explicitly closes signups in either mode; `GARAGELOG_ALLOW_SIGNUP=1` explicitly opens them. Keep the proxy's access restrictions in place either way.

### Tailscale Serve pilot (Linux host)

This is a private test on devices you already control, not a public link. Sign the host, phone, and second client into the same private Tailscale network. Restrict the host's HTTPS access to the test devices or user, and check that it isn't already serving another app on port 443. Use [Serve](https://tailscale.com/docs/reference/tailscale-cli/serve), not Funnel. Before the first HTTPS run, check that the [certificate hostname](https://tailscale.com/docs/how-to/set-up-https-certificates) contains no private names: it will appear in public certificate logs even though the service stays private.

1. Build the full app as shown above. Stop any other GarageLog instance on port 8765. From `demo`, start a fresh local database:

   ```sh
   umask 077
   PILOT_DIR=$(mktemp -d "$HOME/garagelog-pilot.XXXXXXXX") &&
     env -u GARAGELOG_PRIVATE_ORIGIN PORT=8765 GARAGELOG_DB="$PILOT_DIR/garage.sqlite3" GARAGELOG_ALLOW_SIGNUP=1 python3 server.py
   ```

2. Create one disposable account at `http://127.0.0.1:8765`. Stop Python with Ctrl+C. Leave that terminal open so it still has `PILOT_DIR`.
3. In a second terminal on the same host, start Serve in the foreground. Check that the output says it is available within your tailnet. Leave it running:

   ```sh
   tailscale serve --https=443 http://127.0.0.1:8765
   ```

4. Back in the first terminal, replace the example below with the exact HTTPS URL Serve printed, without the trailing slash. Restart with the same test database and with registrations closed:

   ```sh
   PORT=8765 GARAGELOG_DB="$PILOT_DIR/garage.sqlite3" GARAGELOG_ALLOW_SIGNUP=0 \
     GARAGELOG_PRIVATE_ORIGIN=https://garage-host.example.ts.net python3 server.py
   ```

5. On your phone, turn off Wi-Fi but leave Tailscale connected. Open the HTTPS URL, sign in and add a dummy vehicle. Sign in on a second enrolled client and confirm it sees that vehicle. Restart the app with the command from step 4 and confirm the record remains. On a client with Tailscale disconnected, confirm the same URL doesn't open.
6. Stop Serve and Python with Ctrl+C in their respective terminals. Keep real records out of the pilot until you have tested backup and recovery.

### First launch on a headless Linux VM

A cloud VM with only SSH access can run the same private pilot. Do not open the GarageLog port in its cloud security list or firewall. Build the account app on the VM using the commands above. Reconnect from your laptop using the exact SSH username, host, and key options that already work, adding this local forward:

```sh
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@vm-host
```

Replace `user@vm-host` with your existing SSH target and retain any key options. Keep that session open; inside it, run step 1 of the Tailscale pilot. Open `http://127.0.0.1:8765` **on your laptop**, create the disposable account, and stop the server. The forward carries traffic to the VM's loopback listener, without opening port 8765 to the internet. If the laptop port is already occupied, stop the conflicting process or use a different local port. Continue with the private Serve pilot, using the same VM database and closed registrations. Keep a backup on a separate device before using any real records; a VM's local disk alone is not a backup.

### Check the private pilot from the VM

Once the account build and Python server are running, use a separate shell on the VM:

```sh
python3 pilot_check.py --port 8765 --origin https://garage-host.example.ts.net
```

Use the exact HTTPS origin configured on the server, or omit `--origin` for local mode. The read-only check connects to `127.0.0.1`, verifies the expected database response, the production account build (not the browser-only preview), the frontend scripts/styles, and closed signup in private mode. It doesn't open ports, require login, test HTTPS or verify proxy access restrictions. Run the actual two-device pilot above before relying on the host.

### Launch from the phone home screen

Once the private HTTPS pilot is running, open its exact URL in Safari on the iPhone, choose **Share > Add to Home Screen**, enable **Open as Web App** if shown, and tap **Add**. On compatible Android browsers, use the browser's installation or home-screen shortcut option. GarageLog includes its own icon and standalone web app metadata. Availability and wording depend on the browser.

Launch from the icon, sign into your existing test account if necessary, and verify that the dummy vehicle and a new service entry appear on the second client. The app still needs access to the private server, including Tailscale if used. No service worker caches account data, no offline edits are supported, and the browser-only preview may have separate local storage when launched from the home screen. Use the account build for cross-device records.

## Check a running backend

`curl --fail --silent --show-error http://127.0.0.1:8765/api/health` checks that the server can open its SQLite database and read the expected schema. With the private proxy enabled, use its configured HTTPS URL instead of the loopback URL. A 200 means the database is readable, and a 503 means it is unavailable. This does not test sign-in, writes, or the frontend; use the pilot steps above to verify those app flows.

### Request logging

The local server emits one JSON record to stderr for each HTTP response (INFO for successful responses, WARNING for 4xx, ERROR for 5xx). It includes a UTC timestamp, HTTP method, status, templated route, and elapsed milliseconds from request handling to response headers. For example:

```json
{"timestamp":"2026-12-24T12:00:00+00:00","level":"INFO","event":"http_response","method":"PATCH","route":"/api/vehicles/{vehicleId}","status":200,"duration_ms":2.51}
```

Routine HTTP logs omit request/response bodies, cookies, headers, client IPs, query strings, and actual vehicle/record IDs. Unknown paths receive a generic label; protocol errors without a response use a separate event with no status. This is local process logging, not an observability service or audit trail. A future host should manage log retention separately; review any proxy or platform logs independently.


## Back up the garage before using real data

From `demo`, choose a new filename in an existing private directory on a local drive that supports hard links (such as ext4 or NTFS):

```sh
python3 backup_db.py "$HOME/garagelog-backup.sqlite3"
```

Use the same `GARAGELOG_DB` value as your running server if you changed it. This takes a consistent snapshot using SQLite while the server runs. Existing files are never overwritten. The backup contains vehicle history and account password hashes, but not active sessions. Keep it private, out of Git, and preferably on a separate encrypted drive.

After making or transferring a backup, verify the completed file without starting the app:

```sh
python3 backup_db.py --verify "$HOME/garagelog-backup.sqlite3"
```

The check reads the standalone snapshot without changing it, checks SQLite integrity, expected table columns, foreign-key relationships and absence of active sessions. It exits nonzero on failure and does not display account or garage contents. Run it on a completed backup, not on a live database or a file with SQLite journal sidecars. Passing is not proof of a successful login or that the backup contains all expected records; still perform the recovery test below.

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

The preview has a fictional garage, requires no separate GarageLog sign-in, and saves changes in local storage on the current browser. It does not sync across devices or use the SQLite account system. Use **Reset sample data** to start over or **Export garage** for a dated JSON copy. Filenames identify preview versus account exports. The date is in UTC. To copy records into an empty signed-in account, use its **Import garage** button. Check the listed vehicles carefully: preview exports may contain fictional samples. Exports are separate from a SQLite database backup.

## Try this flow

1. Add a vehicle with make, model, year, and odometer.
2. Log a service with mileage, date, cost, and an optional future reminder by mileage or date. On narrow screens, use **Quick actions for** at the top of Overview to choose the vehicle, then tap **Log service** or **Track problem**. Both forms show which vehicle will receive the entry.
3. Track a problem, use **Edit** to rename it or revise possible fixes while it is open, and record what worked when you resolve it.
4. Search service history or filter problems by open/resolved. Edit an open problem to revise its title, symptoms, or possible fixes; reopen resolved problems before editing. Use **Edit vehicle** in the overview to correct the year, make, model or nickname without changing maintenance history or mileage. Update the odometer separately to see reminders react. For services with a due date, **Add to calendar** downloads an all-day event (.ics) for manual import. It is a one-time copy, not a live calendar sync; mileage-only reminders stay in GarageLog.
5. Export your garage. For repeat work, use the same service title (for example, “Engine oil & filter”); the newest recorded service in that category controls the next reminder.

## Check it

```sh
python3 -m unittest -v test_server.py test_backup_db.py test_pilot_check.py
npm run build
```

The HTTP integration test covers authentication, persistence, protected writes, and two-account data isolation. For production, replace the preview API with the authenticated service, migrate the demo storage to the intended hosted backend, add recovery/rate limiting and deployment configuration, and test it in a real hosted environment. No AWS resources were changed or deployed by this demo.

### Import a garage export

The authenticated `POST /api/garage/import` endpoint accepts a nonempty version 1 JSON export up to the normal 64 KiB API limit. It validates all records before writing, assigns new IDs, and requires the signed-in account to have no vehicles. An existing garage is never merged or overwritten. In the empty account overview, choose **Import garage**, select a JSON export of at most 64 KiB, review vehicle names and record counts, and select **Confirm import**. The preview cannot import, and accounts with vehicles cannot import. Do not copy sample vehicles unless you intend to keep them.
