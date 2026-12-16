# Push notifications (#38)

Net Care sends push notifications through the installable web app (Web Push with VAPID keys). There is no app store app and no Firebase project to set up: the browser's own push service (Google, Mozilla, Apple, Microsoft) delivers them.

## Turn it on

1. Generate keys once, on any computer with the backend installed:

   ```bash
   cd daycare-management-system/backend
   python scripts/generate_vapid_keys.py
   ```

2. On Railway, add the two printed lines as `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`, plus `VAPID_SUBJECT=mailto:you@yourdomain.com`.
3. Redeploy. The API starts a small sender that checks the queue every `PUSH_SEND_INTERVAL_SECONDS` (default 10).

Keep the keys. New keys turn notifications off on every device, and families have to turn them on again. Until both keys are set, nothing is queued or sent and the "Notifications" card is hidden.

## What people get

| Who | Notification | Notes |
|---|---|---|
| Parents | Drop-off and pickup | "Lila was checked in. Dropped off at 8:05 AM." |
| Parents | Incident reports | Only after staff mark the parent notified (same rule as the portal). Says only that a report is waiting. |
| Parents | New messages from the center | Says only that a message is waiting, never the text. |
| Parents | Center alerts and closures | Title and first 140 characters. A future-dated alert goes out at 7 AM (center time) on its start day. |
| Parents | Daily updates | Feed entries wait out `PARENT_FEED_DELAY_MINUTES` like the portal, and are skipped if staff deleted the entry. A burst of entries becomes one notification. Also "daily report is ready". |
| Staff and admins | New parent messages | |
| Staff and admins | Absence reports from parents | |

Everyone can switch each kind off from the "Notifications" card (parent Home tab, staff Messages page).

## Privacy rules

- Custody (#26): guardians whose link is revoked get nothing about that child. The link is checked again right before sending, so a change made after the push was queued still counts.
- Lock screens are public: messages and incidents never show their content, and no other child is named.
- Signing out unregisters the device, so a shared tablet stops getting that account's notifications. The 15-minute idle sign-out keeps it (same person, same device).
- The server only sends to known push services (`fcm.googleapis.com`, Mozilla, `web.push.apple.com`, Windows). Any other address is refused.
- Sent and skipped rows are deleted after 7 days.

## iPhone and iPad

Apple allows web push only for apps added to the Home Screen, on iOS 16.4 or newer. In Safari the card explains the steps: Share, then Add to Home Screen, then open the app from the Home Screen and tap "Turn on".

## Endpoints

Parents use `/api/v1/parent/notifications`, staff use `/api/v1/notifications`. Each acts only on the signed-in person.

- `GET ""`: whether push is on, the public key, this person's choices and device count
- `PUT /preferences`: `{ "daily_updates": false }`
- `POST /subscriptions`: the browser's `PushSubscription` JSON
- `POST /subscriptions/remove`: `{ "endpoint": "..." }`
- `POST /test`: sends a test notification now
