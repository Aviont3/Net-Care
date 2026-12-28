# Pickup by someone other than a parent

A child leaves with a guardian who may pick up, or with someone a guardian signed for.

1. **Signed ahead.** The parent opens the portal, taps **Sign for a pickup**, names the person, picks the day (or up to
   90 days) and signs. The app gives a 6-digit code to pass on. One signature can cover brothers and sisters.
2. **Asked at the door.** Staff tap the child on the kiosk, then **Someone else**, then **Ask the parent now**. Guardians
   who may sign get a push (if turned on) and an email. The kiosk moves on by itself once a parent signs or declines.
3. **On paper.** If the parent can't use the app, staff record what written permission they were given and confirm with
   the password of the account signed in on the kiosk.

Every time, staff record that they checked a photo ID or know the person, and how the child left. The child's page
(**Authorized Pickups**) keeps the signature and the release together.

Rules, in `backend/app/services/pickup.py`:

- Only a guardian who has custody and may pick up can sign. If that changes later, their passes stop working.
- A guardian blocked under Custody can't be named, and paper permission doesn't get around the block.
- The older staff-kept Authorized Pickups list is contact information. It does not replace a parent's signature.

`REQUIRE_PICKUP_SIGNATURE=false` turns the signature rule off. Custody blocks still apply.

Written for 89 Ill. Adm. Code 406.12 (day care homes): written designation by the parents, photo ID from people the
caregiver does not know, and a record of who took the child, when and how. This is not legal advice.
