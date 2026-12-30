# Progress follows the account

A player's range and destroyed count live in the browser's cookie and, while a portfolio account is logged in, in
that account's copy. Logging out clears them from the browser, and every destroyed dummy is added to the account's
count as it happens. That keeps the count exact across browsers, and one account's progress can never be handed to
the next account that logs in on the same browser.

## Considered Options

- **Logout keeps the browser's progress.** This is how it worked before. Dropped: the browser then had to remember
  whose progress it held, and one action while logged out handed the last account's count to the next account.
- **Progress stays with the last account even through logged-out play.** Rejected: play while logged out could then
  never join a new account on a browser that had ever logged in.
- **Keep the higher of the browser's count and the account's.** Dropped: it lost dummies in ordinary use, for
  example on a phone that logged in a week earlier and still showed an old count.

## Consequences

- After logging out, the menu shows a count of 0 and no range until the next login.
- Play while logged out belongs to nobody and joins whichever account logs in next.
