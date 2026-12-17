---
name: table-booking
description: Use for any request to reserve, check, change or cancel a table. Defines the confirmation flow, reservation states, and email reporting.
---

# Table Booking Skill

## Flow
1. Identify venue, date (YYYY-MM-DD), time (HH:MM) and party size. Ask for anything missing.
2. `check_availability`. If unavailable, explain the reason and offer another time.
3. Show a preview and ask the user to confirm. Only after an explicit "yes" call `create_booking` with `user_confirmed=true`.
4. Report reference, status and email status exactly as returned.

## States
pending (waiting for the restaurant owner) -> confirmed or rejected; the user may cancel (cancelled).

## Emails
The app emails the visitor (with a PDF of the booking) and the restaurant owner after the booking is saved. Statuses: sent, failed (will retry), logged_only (SMTP not configured, nothing was delivered). Never say "email sent" unless the status is sent.

## Always say
"The request is with the restaurant. It is only confirmed once the owner accepts it."
