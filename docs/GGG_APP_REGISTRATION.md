# GGG OAuth app registration request (draft)

**Status as of 2026-12-17:** GGG's developer docs say "We are currently unable to process new applications." Keep this ready and send it when the "Registering your Application" section of https://www.pathofexile.com/developer/docs reopens (it will name the address/form). Historically requests went to oauth@grindinggear.com. Send it from the email on your PoE account.

Fill in the `<...>` parts before sending.

---

**Subject:** OAuth application request: poe2-advisor (personal, public client)

Hello,

I'd like to register an OAuth application for a personal, non-commercial Path of Exile 2 build analysis tool.

- **Account name:** <MY_POE_ACCOUNT_NAME#1234>
- **Application name:** poe2-advisor
- **Client type:** Public (desktop CLI on my own computer; no server, no distributed client secret)
- **Grant type:** Authorization Code with PKCE (S256)
- **Scopes:** `account:profile`, `account:characters`
- **Redirect URIs:** `http://127.0.0.1:49152/callback`, `http://127.0.0.1:49153/callback`, `http://127.0.0.1:49154/callback`
- **Realm:** poe2
- **Contact:** <your email>
- **Source:** private repository; I can share it on request.

**What it does:** On my command, it reads my own character list and character data (`/character/poe2`), saves a local snapshot, and runs it through Path of Building's open-source calculation engine to analyse my build. It does not read the game client, game files, screen, clipboard or logs, sends no inputs to the game, and is not redistributed. Expected volume is a handful of requests per day, at most a few per minute while syncing. It follows the X-Rate-Limit headers and Retry-After, and identifies itself with `User-Agent: OAuth <client_id>/<version> (contact: <email>)`.

It shows the notice "This product isn't affiliated with or endorsed by Grinding Gear Games in any way."

Thank you,
<name>
