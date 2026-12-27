class EmailDoesNotExists(Exception):
    pass


class EmailExistsOrDeleted(Exception):
    pass


class InvalidToken(Exception):
    pass


class SessionAlreadyExists(Exception):
    pass


class SessionTempered(Exception):
    pass


class WrongEmailOrPass(Exception):
    pass


class TooManyLoginAttempts(Exception):
    pass


class VerificationNotExpired(Exception):
    pass


class VerificationClosed(Exception):
    pass


class WrongEmployeeSelection(Exception):
    pass
