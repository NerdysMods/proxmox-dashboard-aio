# Proxmox Dashboard AIO

An all-in-one page for your homelab. It shows your apps, server, storage, backups and cameras, and tells you in plain words when something needs a look.

![The home page](docs/home.png)

## Install

You need a computer, VM or container on your network with [Docker](https://docs.docker.com/engine/install/) and git.

```bash
git clone https://github.com/NerdysMods/proxmox-dashboard-aio.git
cd proxmox-dashboard-aio
docker compose up -d
```

Then open `http://<that computer's address>:8088`. The page walks you through the rest:

1. **Pick a password.**
2. **Connect Proxmox.** It gives you three commands to paste in Proxmox's Shell. They make a key that can look but not change anything.
3. **Tick your apps.** It looks through your containers and VMs and finds the ones it knows.

There are no files to edit. Everything else is in the **Settings** tab.

**Docker and Proxmox are all you need.** There's nothing else to download, and no accounts to make:

| Job | How it's done |
|---|---|
| Is each app up? | Built in |
| Drive health | Built in. It shows what Proxmox reads from each drive |
| Problems and warnings | Built in, on the Home tab |
| Phone alerts | Optional. Install the free [ntfy](https://ntfy.sh) app on your phone and pick a topic name. There's no server to run |
| Using it away from home | Optional. Any VPN works, such as WireGuard or Tailscale |

If you already run Uptime Kuma, Scrutiny or your own ntfy server, they show up as tiles like any other app.

## What you get

| Tab | What's there |
|---|---|
| **Home** | A box that lists current problems, your apps with a green or red dot, and live cameras |
| **Events** | Recorded clips from your cameras, newest first. Shows up once you [turn it on](#camera-events) |
| **Server** | CPU, memory, disk, waiting updates, every container and VM with the busiest first, and 24-hour graphs |
| **Storage** | How full each storage is, ZFS pool health, and the health of each drive |
| **Backups** | The last good backup of every container and VM, and any that failed |
| **Settings** | Everything you can change: apps, layout, colors, cameras, alerts and warnings |

**The Events tab**, with drawn example pictures instead of real cameras:

<img src="docs/events.png" width="420" alt="The Events tab with example events"> <img src="docs/events-popup.png" width="420" alt="An example event open in the pop-up window, with arrows on both sides">

**The Server tab, and Home on a phone:**

<img src="docs/server.png" width="640" alt="The Server tab"> <img src="docs/phone.png" width="220" alt="On a phone">

**Phone alerts**, if you turn them on, send one message when a problem starts and a quiet one when it's fixed.

## Make it yours

![Four different looks](docs/looks.png)

Open the **Settings** tab at the top, next to Backups. In **Layout and colors**:

- **Colors:** pick a ready-made look, dark or light, or any two colors of your own. The text adjusts so it stays readable.
- **Layout:** tile size, page width, and what's on the Home page.

In **Apps**, drag apps where you want them, and rename or move whole sections. In **Tabs**, drag the tabs at the top into any order, or hide the ones you don't use.

<img src="docs/settings.png" width="640" alt="The Layout and colors settings">

And this is the top of the **Settings** tab:

<img src="docs/settings-tab.png" width="640" alt="The Settings tab, with the list of apps">

## My own setup

The pictures above use made-up numbers. These are from my real server, using the Black look, with the cameras and private details blurred.

![My home page, with the cameras blurred](docs/my-home.png)

<img src="docs/my-storage.png" width="480" alt="My Storage tab"> <img src="docs/my-server.png" width="300" alt="My Server tab">

## If it didn't find something

Everyone's setup is different. Anything it couldn't fully find is listed for you, usually with the name and icon already filled in:

- **New app found** shows up by itself when you add a container or VM in Proxmox. It looks for a web page in there first, so when you press **Add it**, the form is already filled in.

<img src="docs/new-app.png" width="640" alt="The dashboard found a new app and asks if you'd like to add it">

- **Find my apps** shows the containers and VMs where it found no page. Tick the ones you want. If one has a page, type its address.
- **Add an app by hand** works for anything with a web address, even if it isn't in Proxmox. Type the address, and it fills in the rest if it knows the app. Or pick the container under **Runs in**, and it finds the address.
- **Runs in** links an app to its container or VM, so its CPU and memory show on the tile.
- **Containers and VMs** lets you turn off warnings for ones you switch off or don't back up on purpose.
- **Warnings** changes when you get warned, for example for a drive that is meant to run nearly full.

For VMs, Proxmox only knows the address if the [QEMU guest agent](https://pve.proxmox.com/wiki/Qemu-guest-agent) is installed. Containers work without it, and so does a router VM that your Proxmox server uses as its gateway.

It recognises these: Plex, Jellyfin, Emby, Immich, Navidrome, Audiobookshelf, Kavita, Komga, Calibre-Web, Sonarr, Radarr, Lidarr, Prowlarr, Bazarr, Jellyseerr, Overseerr, Tautulli, qBittorrent, SABnzbd, Transmission, Nextcloud, Paperless, Syncthing, Vaultwarden, Pi-hole, AdGuard Home, Nginx Proxy Manager, OPNsense, pfSense, UniFi, Home Assistant, Node-RED, Zigbee2MQTT, Frigate, Neolink.NET, Proxmox Backup Server, Portainer, Uptime Kuma, Grafana, Prometheus, Netdata, Scrutiny, Gitea, Forgejo, n8n, Open WebUI, Homepage, Homarr and ntfy. To add one, put a line in the list at the top of [`app/tiles.py`](app/tiles.py).

## Optional extras

- **Cameras:** any camera with an RTSP address. Paste it in Settings. Playback uses [go2rtc](https://github.com/AlexxIT/go2rtc).
- **CPU temperature, fans and power:** Proxmox doesn't share these, so Settings gives you a small helper to paste on the server. `dashboard-sensors remove` takes it off again.
- **Camera events:** see below.
- **Internet speed:** works if your router (like OPNsense) runs in Proxmox.

## Camera events

This works with [Neolink.NET](https://github.com/borexola/Neolink.NET), which records Reolink cameras. In the folder where you installed the dashboard, tell it where the recordings are:

```bash
echo "RECORDINGS=/path/to/recordings" >> .env
docker compose up -d
```

It's the folder that has one folder for each camera inside, and Docker has to be able to read it. The dashboard only ever reads it.

Click an event in the **Events** tab, or press **Watch newest**, and it plays in a pop-up. Use the arrows on screen or on your keyboard to go through the rest. If you stay on the newest one, new events play by themselves as they come in.

A camera gets its own name on its events when its stream address in Settings has the recordings folder's name in it, like `cam1` in `rtsp://192.168.1.20:8554/cam1/mainStream`.

## Everyday things

```bash
git pull && docker compose up -d --build                          # update
docker compose exec dashboard python -m app reset-password        # forgot the password
docker compose restart dashboard                                  #   (run this after a reset)
docker compose logs dashboard                                     # something's wrong
docker compose down                                               # stop it, keep the settings
```

The version you have is at the bottom of the dashboard. Every update is listed in [What's new](CHANGELOG.md).

To use another port, change `8088` in `docker-compose.yml`.

Just want to look around first? This shows made-up numbers at port 8089:

```bash
docker compose run --rm -e DEMO=1 -p 8089:8080 --no-deps dashboard
```

## Is it safe?

- It only ever **reads** from Proxmox. The setup commands use Proxmox's own read-only role, and you get a warning if you paste a key that can do more.
- With a self-signed certificate, it remembers the exact one it saw during setup and won't send the key to anything else.
- You need the password to see anything. You can let your home network look without it in Settings.
- When you sign in, you pick how long that device stays signed in. **Sign out everywhere** in Settings, under Name and password, signs out every browser at once, for example if you lose a phone.
- Your Proxmox key and camera passwords are saved in the `data` volume, and the web page never shows them again.
- The page itself is plain HTTP, meant for your home network. **Don't open it to the internet.** To reach it from outside, use a VPN like Tailscale or WireGuard.
- App icons load from the [Dashboard Icons](https://github.com/homarr-labs/dashboard-icons) project through jsDelivr. Without internet you get letters instead.

## Good to know

- It's new, and was built on Proxmox VE 9 with a single server. Clusters should work, but haven't been tested on a real one. If something looks off, please open an issue.
- Backups are read from Proxmox's logs, because a read-only key can't list the files. If you delete a backup file by hand, it still shows as done.
- Drives behind some hardware RAID cards show "Can't tell" for health.

## For developers

Plain Python and JavaScript. The only package is Pillow, which makes small pictures for the Events tab, and it runs without that too.

```bash
python3 -m unittest tests.test_dashboard    # uses a pretend Proxmox server
DEMO=1 PORT=8089 python3 -m app             # run it with made-up numbers
```

MIT license. This project isn't made by or connected to Proxmox Server Solutions GmbH.
