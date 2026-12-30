"""Basic authentication for the remote view (websockify auth plugin).

The password comes from DESKTOP_VIEW_PASSWORD, so it never appears in a process
command line. Comparison is constant-time.
"""

import base64
import hmac
import os

from websockify.auth_plugins import AuthenticationError


class EnvBasicAuth:
	realm = "Remote desktop"

	def __init__(self, src=None):
		self.user = os.environ.get("DESKTOP_VIEW_USER", "desktop").encode()
		password = os.environ.get("DESKTOP_VIEW_PASSWORD", "")
		if len(password) < 12:
			raise SystemExit("DESKTOP_VIEW_PASSWORD must be set and at least 12 characters long")
		self.password = password.encode()

	def authenticate(self, headers, target_host, target_port):
		header = headers.get("Authorization") or ""
		if not header.startswith("Basic "):
			self._demand()
		try:
			user, _, password = base64.b64decode(header[6:], validate=True).partition(b":")
		except ValueError:
			self._demand()
		user_ok = hmac.compare_digest(user, self.user)
		password_ok = hmac.compare_digest(password, self.password)
		if not (user_ok and password_ok):
			self._demand()

	def _demand(self):
		raise AuthenticationError(
			response_code=401,
			response_headers={"WWW-Authenticate": f'Basic realm="{self.realm}"'},
			response_msg="Unauthorized",
		)
