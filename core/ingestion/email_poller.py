"""EmailPoller — connects to IMAP and fetches unread emails."""

import email
import os
from typing import Dict, List

import imapclient

from core.ingestion.email_parser import parse_email


class EmailPoller:
    """Poll an IMAP mailbox for unread emails."""

    def __init__(self):
        self.host = os.getenv("EMAIL_HOST", "imap.gmail.com")
        self.port = int(os.getenv("EMAIL_PORT", "993"))
        self.user = os.getenv("EMAIL_USER", "")
        self.password = os.getenv("EMAIL_PASSWORD", "")
        self.folder = os.getenv("EMAIL_FOLDER", "INBOX")
        self.max_fetch = int(os.getenv("EMAIL_MAX_FETCH", "10"))

    def fetch_new_emails(self) -> List[Dict]:
        """
        Connect to the IMAP server, fetch unread emails, mark them as SEEN,
        and return parsed message dicts. Any error returns an empty list.
        """
        if not self.user or not self.password:
            print("[EmailPoller] EMAIL_USER or EMAIL_PASSWORD not configured")
            return []

        client = None
        try:
            client = imapclient.IMAPClient(self.host, port=self.port, ssl=True)
            # Outlook.com / Office365 requires OAuth2; plain login is blocked.
            # If the server advertises XOAUTH2 we could use it, but for now
            # we attempt plain login and let the caller know if it fails.
            client.login(self.user, self.password)
            client.select_folder(self.folder)

            uids = client.search(["UNSEEN"])
            if not uids:
                return []

            # Take the most recent max_fetch
            uids_to_fetch = uids[-self.max_fetch:]
            fetched = client.fetch(uids_to_fetch, ["RFC822"])

            results: List[Dict] = []
            for uid in uids_to_fetch:
                try:
                    raw_email = fetched.get(uid, {}).get(b"RFC822", b"")
                    if not raw_email:
                        continue
                    msg = email.message_from_bytes(raw_email)
                    parsed = parse_email(msg)
                    parsed["_uid"] = uid
                    results.append(parsed)
                    # Mark as seen after successful parsing
                    client.set_flags([uid], [imapclient.SEEN])
                except Exception as e:
                    print(f"[EmailPoller] Failed to parse email uid={uid}: {e}")
                    continue

            return results

        except Exception as e:
            print(f"[EmailPoller] Connection or fetch error: {e}")
            return []
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass
