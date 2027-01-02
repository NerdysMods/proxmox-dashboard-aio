# What's new

The version you're running is at the bottom of your dashboard. To update, see [Everyday things](README.md#everyday-things).

## 0.4.1 (January 1, 2027)

**New**
- **Pause and sound buttons on live cameras.** They're under the picture. Pausing freezes the picture, and you can still zoom in on it. Playing again goes straight back to live. The space bar works too.

**Changed**
- The sound button on recorded events now says **Sound on** or **Sound off**, and events play with sound. They used to start silent every time.
- Your choice is remembered in that browser, for live cameras and events alike. **All cameras** always stays silent.

## 0.4.0 (December 31, 2026)

**New**
- **New app found.** When you add a container or VM in Proxmox, your dashboard notices within a minute or so and asks if you'd like to add it. **Add it** opens the form with everything already filled in: address, name, icon, description, section and which container it runs in. **No thanks** hides it for good.
- **Adding an app by hand does more for you.** Pick a container and it finds the page. Type an address and it works out the app and the container by itself, without pressing Check it.
- New apps go into the section where similar apps already are, instead of the first one in the list.
- Knows [Streamer TV](https://github.com/NerdysMods/streamer-tv).

If you've removed an app from your dashboard, it won't ask about that one again.

## 0.3.2 (December 31, 2026)

- **Remember me** on the sign-in page: until you close the browser, 1 day, 1 week, 30 days, or unlimited on that device.
- **Sign out** is now also in Settings, under Name and password. If other browsers are signed in, **Sign out everywhere** signs them all out.
- Signing out also closes any camera pop-up and stops its video.

Browsers that are already signed in stay signed in.

## 0.3.1 (December 27, 2026)

- New **Tabs** section in Settings: drag the tabs at the top into any order, or hide the ones you don't use.
- Opening the Events tab now just shows your events. Click one, or press **Watch newest**, to open the pop-up.
- Example pictures of the Events tab on the project page.

## 0.3.0 (December 27, 2026)

**New**
- **Events tab** for people who record their cameras with Neolink.NET. Opening it plays the newest event in a pop-up window. The arrows go to the next one, and if you stay on the newest, new events play by themselves.
- Pick a camera, or just people, vehicles, animals or motion.
- The latest events also show on the Home page, and each camera shows its events today and when the last one was. Both can be turned off in Layout and colors.
- The Back button on a phone or in a browser now closes a camera pop-up instead of leaving the page.

**Fixed**
- Pictures and icons no longer flicker when the page refreshes.

To turn on events, see [Camera events](README.md#camera-events).

## 0.2.3 (December 27, 2026)

- New pictures from a real server that runs this dashboard. Nothing in the dashboard itself changed.

## 0.2.2 (December 27, 2026)

- The demo now has the Settings tab, so you can look at it before you install. Nothing can be changed there.
- New pictures that show the Settings tab.
- Older server pages, like iDRAC on 12th generation Dell servers, no longer show as down.

## 0.2.1 (December 27, 2026)

- The version now shows at the bottom of every page, with a link to this list.
- After a password reset, you go straight back to your dashboard instead of being asked to connect Proxmox again.

## 0.2.0 (December 27, 2026)

**New**
- **Layout and colors** in Settings: nine ready-made looks, dark and light, or any two colors of your own. Also tile size, page width, which tabs show, and what's on the Home page.
- Drag apps to reorder them or move them to another section. Sections can be renamed and moved.
- **Check it** tests an app's address and fills in its name, icon and section.
- Containers and VMs without a page are listed, usually with the name and icon filled in, so adding them takes one click.
- Your router is found by itself when it runs in Proxmox, even without the guest agent.

**Fixed**
- An app with no web address showed as down even while its container was running.

## 0.1.0 (December 27, 2026)

- First version: apps, server, storage, backups, cameras, warnings and phone alerts.
- Homepage was shown as AdGuard Home when finding apps. Fixed the same day.
