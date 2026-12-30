"""The one refusal of the package."""


class HandoverRefused(Exception):
	"""The input cannot be turned into a correct hand-over.

	Carries every problem found, so that one run reports all of them; nothing is written and no document id is issued.
	"""

	def __init__(self, problems: list[str]):
		self.problems = list(problems)
		super().__init__("\n".join(self.problems))
