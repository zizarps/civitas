# ADR 0007: Emails are queued in the notifications table

Status: accepted

## Context
Some people need to hear about a critical incident while CIVITAS is closed. A mail server can be slow or down, and that must not delay or undo the work of an operator. Email also takes information out of the application, to mailboxes the municipality may not control.

## Decision
- A notification that also goes by email is marked as pending in the same transaction as the change it reports. The Celery worker looks for pending ones every 15 seconds.
- The worker schedules the next attempt before sending. It tries four times over 80 minutes, never sends a notice older than a day, and gives up at once if the server refuses the address for good.
- Before sending it checks again that the notice is unread, the person still wants it, and the account and the municipality are active.
- The message says what happened, in which municipality and when, and links to the incident. The address of the incident, its description and the notes stay in the application, behind the sign-in.
- Everyone chooses for themselves, by kind of notice, and email starts off.
- Messages go through the standard library to any SMTP server. The password is given to the worker only.

## Alternatives
- **Sending from the request**: a slow mail server would hold the operator's screen, and an error would leave no trace to retry.
- **A Celery task per email**: Redis keeps nothing on disk here, so a restart would lose them.
- **The API of a mail provider**: ties every municipality to one company.

## Consequences
- An email can arrive up to 15 seconds after the notice, or twice if the worker dies right after sending. Both copies carry the same `Message-ID`.
- Email informs. It does not replace the radio or the phone for dispatch.
- The public demo never sends email: its accounts are public and their addresses do not exist.
