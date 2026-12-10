"""Problems the user can understand and act on."""


class Problem(Exception):
    """Something went wrong that the user should be told about in plain words.

    The message is written for the user. A command that meets a Problem prints
    the message and stops; it never shows Python's own error report.
    """
